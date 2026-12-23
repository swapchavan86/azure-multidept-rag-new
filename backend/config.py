from pydantic import Field, model_validator
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    AZURE_STORAGE_CONNECTION_STRING: str
    AZURE_BLOB_CONTAINER_NAME: str = "documents"
    AZURE_SEARCH_ENDPOINT: str
    AZURE_SEARCH_ADMIN_KEY: str
    AZURE_SEARCH_INDEX_NAME: str = "multidept-rag-index"
    GEMINI_API_KEY: str
    ANTHROPIC_API_KEY: str
    OPENAI_API_KEY: str | None = None
    AZURE_DOCUMENT_INTELLIGENCE_ENDPOINT: str | None = None
    AZURE_DOCUMENT_INTELLIGENCE_KEY: str | None = None
    INGESTION_QUEUE_ENABLED: bool = False
    AZURE_INGESTION_QUEUE_NAME: str = "document-ingestion"
    INGESTION_QUEUE_MAX_DEQUEUE_COUNT: int = Field(default=3, ge=1, le=20)
    INGESTION_QUEUE_VISIBILITY_TIMEOUT_SECONDS: int = Field(default=900, ge=60, le=3600)
    INGESTION_QUEUE_LEASE_RENEW_INTERVAL_SECONDS: int = Field(default=300, ge=15, le=1800)
    INGESTION_STATUS_RETENTION_DAYS: int = Field(default=7, ge=1, le=365)
    INGESTION_STATUS_CLEANUP_INTERVAL_SECONDS: int = Field(default=86400, ge=60)
    DOCUMENT_ARCHIVE_PREFIX: str = "archive"
    ARCHIVED_BLOB_ACCESS_TIER: str = "Cool"

    @model_validator(mode="after")
    def validate_queue_timing(self):
        if self.INGESTION_QUEUE_LEASE_RENEW_INTERVAL_SECONDS >= self.INGESTION_QUEUE_VISIBILITY_TIMEOUT_SECONDS:
            raise ValueError("Queue lease renewal interval must be shorter than the visibility timeout.")
        if self.ARCHIVED_BLOB_ACCESS_TIER not in {"Hot", "Cool", "Cold", "Archive"}:
            raise ValueError("ARCHIVED_BLOB_ACCESS_TIER must be Hot, Cool, Cold, or Archive.")
        if not self.DOCUMENT_ARCHIVE_PREFIX.strip("/"):
            raise ValueError("DOCUMENT_ARCHIVE_PREFIX cannot be empty.")
        return self

    class Config:
        env_file = ".env"
        extra = "ignore"


settings = Settings()
