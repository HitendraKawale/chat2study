from fastapi import APIRouter, BackgroundTasks, Depends, status
from sqlalchemy.orm import Session

from app.api.dependencies import get_owned_chat
from app.db.models import Chat
from app.db.session import get_db
from app.schemas.job import JobResponse
from app.services.job_runner import IngestionJobRunner, run_ingestion_job

router = APIRouter(prefix="/chats", tags=["ingestion"])


@router.post(
    "/{chat_id}/ingest",
    response_model=JobResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
def run_ingestion(
    background_tasks: BackgroundTasks,
    chat: Chat = Depends(get_owned_chat),
    db: Session = Depends(get_db),
) -> JobResponse:
    """Queue an ingestion job and return immediately; poll GET /jobs/{id} for progress."""
    runner = IngestionJobRunner(db)
    job = runner.create_job(chat.id)

    background_tasks.add_task(run_ingestion_job, chat.id, job.id)

    return JobResponse.model_validate(job)
