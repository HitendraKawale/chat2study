from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Any
from uuid import UUID

from sqlalchemy.orm import Session

from app.db.models import Chat, Job
from app.db.session import SessionLocal
from app.workflows.ingestion_graph import IngestionWorkflow

logger = logging.getLogger(__name__)


class IngestionJobRunner:
    def __init__(self, db: Session) -> None:
        self.db = db

    def create_job(self, chat_id: UUID) -> Job:
        """Create a queued ingestion job for a chat without running it."""
        chat = self.db.get(Chat, chat_id)
        if chat is None:
            raise ValueError(f"Chat not found: {chat_id}")

        job = Job(
            chat_id=chat.id,
            job_type="ingest_chat",
            status="queued",
            attempts=0,
        )
        chat.status = "queued"
        self.db.add(job)
        self.db.commit()
        self.db.refresh(job)
        return job

    def execute(self, chat_id: UUID, job_id: UUID) -> tuple[Job, dict[str, Any]]:
        """Run the ingestion workflow for an existing job using this runner's session."""
        chat = self.db.get(Chat, chat_id)
        job = self.db.get(Job, job_id)
        if chat is None:
            raise ValueError(f"Chat not found: {chat_id}")
        if job is None:
            raise ValueError(f"Job not found: {job_id}")

        try:
            chat.status = "planning"
            job.status = "running"
            job.attempts += 1
            job.started_at = datetime.now(timezone.utc)
            self.db.commit()

            workflow = IngestionWorkflow(self.db)
            state = workflow.invoke(str(chat.id), str(job.id))

            chat.status = "ready"
            chat.complexity_score = state.get("complexity_score")
            job.status = "completed"
            job.finished_at = datetime.now(timezone.utc)
            job.result_payload = state
            job.error_message = None

            self.db.commit()
            self.db.refresh(chat)
            self.db.refresh(job)

            return job, state

        except Exception as exc:
            self.db.rollback()

            chat = self.db.get(Chat, chat_id)
            job = self.db.get(Job, job_id)

            if chat is not None:
                chat.status = "failed"

            if job is not None:
                job.status = "failed"
                job.finished_at = datetime.now(timezone.utc)
                job.error_message = str(exc)

            self.db.commit()

            if job is not None:
                self.db.refresh(job)

            raise

    def run(self, chat_id: UUID) -> tuple[Job, dict[str, Any]]:
        """Create a job and run it synchronously (used by tests/CLI paths)."""
        job = self.create_job(chat_id)
        return self.execute(chat_id, job.id)


def run_ingestion_job(chat_id: UUID, job_id: UUID) -> None:
    """Background-task entrypoint: runs an ingestion job with its own DB session."""
    db = SessionLocal()
    try:
        IngestionJobRunner(db).execute(chat_id, job_id)
    except Exception:
        logger.exception("Ingestion job %s for chat %s failed", job_id, chat_id)
    finally:
        db.close()
