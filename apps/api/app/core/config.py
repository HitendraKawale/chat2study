from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

REPO_ROOT = Path(__file__).resolve().parents[4]

INSECURE_SECRET_KEY = "change-me-in-production"


class Settings(BaseSettings):
    project_name: str = Field(default="Chat2Study", alias="PROJECT_NAME")
    app_env: str = Field(default="development", alias="APP_ENV")
    log_level: str = Field(default="INFO", alias="LOG_LEVEL")

    api_host: str = Field(default="0.0.0.0", alias="API_HOST")
    api_port: int = Field(default=8000, alias="API_PORT")

    database_url: str = Field(
        default="postgresql+psycopg://chat2study:chat2study@localhost:5432/chat2study",
        alias="DATABASE_URL",
    )
    redis_url: str = Field(default="redis://localhost:6379/0", alias="REDIS_URL")

    s3_endpoint: str = Field(default="http://localhost:9000", alias="S3_ENDPOINT")
    s3_bucket: str = Field(default="chat2study", alias="S3_BUCKET")
    s3_access_key: str = Field(default="minioadmin", alias="S3_ACCESS_KEY")
    s3_secret_key: str = Field(default="minioadmin", alias="S3_SECRET_KEY")
    aws_default_region: str = Field(default="us-east-1", alias="AWS_DEFAULT_REGION")
    s3_force_path_style: bool = Field(default=True, alias="S3_FORCE_PATH_STYLE")

    default_chat_provider: str = Field(default="google", alias="DEFAULT_CHAT_PROVIDER")
    default_embedding_provider: str = Field(
        default="google",
        alias="DEFAULT_EMBEDDING_PROVIDER",
    )
    openai_api_key: str | None = Field(default=None, alias="OPENAI_API_KEY")
    anthropic_api_key: str | None = Field(default=None, alias="ANTHROPIC_API_KEY")
    google_api_key: str | None = Field(default=None, alias="GOOGLE_API_KEY")

    ollama_base_url: str = Field(default="http://localhost:11434", alias="OLLAMA_BASE_URL")

    openai_chat_model: str = Field(default="gpt-4o-mini", alias="OPENAI_CHAT_MODEL")
    openai_embedding_model: str = Field(
        default="text-embedding-3-small",
        alias="OPENAI_EMBEDDING_MODEL",
    )
    anthropic_chat_model: str = Field(
        default="claude-sonnet-4-6",
        alias="ANTHROPIC_CHAT_MODEL",
    )
    google_chat_model: str = Field(default="gemini-2.5-flash", alias="GOOGLE_CHAT_MODEL")
    google_embedding_model: str = Field(
        default="models/gemini-embedding-001",
        alias="GOOGLE_EMBEDDING_MODEL",
    )
    ollama_chat_model: str = Field(default="llama3.2:3b", alias="OLLAMA_CHAT_MODEL")
    ollama_embedding_model: str = Field(
        default="nomic-embed-text",
        alias="OLLAMA_EMBEDDING_MODEL",
    )

    playwright_headless: bool = Field(default=True, alias="PLAYWRIGHT_HEADLESS")
    playwright_auth_state_path: Path = Field(
        default=Path("playwright/.auth/default.json"),
        alias="PLAYWRIGHT_AUTH_STATE_PATH",
    )
    local_artifact_staging_dir: Path = Field(
        default=Path(".cache/artifacts"),
        alias="LOCAL_ARTIFACT_STAGING_DIR",
    )

    cors_origins: str = Field(
        default="http://localhost:3000,http://127.0.0.1:3000",
        alias="CORS_ORIGINS",
    )

    model_config = SettingsConfigDict(
        env_file=REPO_ROOT / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    embedding_dimensions: int = Field(default=768, alias="EMBEDDING_DIMENSIONS")
    chunk_size: int = Field(default=1200, alias="CHUNK_SIZE")
    chunk_overlap: int = Field(default=200, alias="CHUNK_OVERLAP")
    retrieval_top_k: int = Field(default=5, alias="RETRIEVAL_TOP_K")

    notes_context_char_limit: int = Field(default=16000, alias="NOTES_CONTEXT_CHAR_LIMIT")

    secret_key: str = Field(default=INSECURE_SECRET_KEY, alias="SECRET_KEY")
    jwt_algorithm: str = Field(default="HS256", alias="JWT_ALGORITHM")
    jwt_expire_days: int = Field(default=7, alias="JWT_EXPIRE_DAYS")

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    @property
    def is_production(self) -> bool:
        return self.app_env.strip().lower() in {"production", "prod"}

    def validate_for_production(self) -> None:
        """Fail fast on configuration that must never reach production."""
        if not self.is_production:
            return
        problems: list[str] = []
        if self.secret_key == INSECURE_SECRET_KEY:
            problems.append("SECRET_KEY must be set to a strong random value")
        if self.s3_secret_key == "minioadmin":
            problems.append("S3_SECRET_KEY must not use the default MinIO credentials")
        if problems:
            raise RuntimeError(
                "Refusing to start in production with insecure configuration: "
                + "; ".join(problems)
            )


settings = Settings()

settings.local_artifact_staging_dir.mkdir(parents=True, exist_ok=True)
settings.playwright_auth_state_path.parent.mkdir(parents=True, exist_ok=True)
