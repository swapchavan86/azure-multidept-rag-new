from typing import Literal
from pydantic import Field, model_validator
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    AZURE_STORAGE_CONNECTION_STRING: str
    AZURE_BLOB_CONTAINER_NAME: str = "documents"
    AZURE_SEARCH_ENDPOINT: str
    AZURE_SEARCH_ADMIN_KEY: str
    AZURE_SEARCH_INDEX_NAME: str = "multidept-rag-index"
    GEMINI_API_KEY: str | None = None
    ANTHROPIC_API_KEY: str | None = None
    OPENAI_API_KEY: str | None = None
    LLM_PROVIDER: Literal["anthropic", "gemini", "openai"] = "anthropic"
    LLM_MODEL: str = "claude-haiku-5-5"
    GEMINI_EMBEDDING_MODEL: str = "gemini-embedding-001"
    GEMINI_EMBEDDING_DIMENSIONS: int = Field(default=768, ge=1, le=3072)
    GEMINI_VISION_MODEL: str = "gemini-3.1-flash-lite"
    ANTHROPIC_VISION_MODEL: str = "claude-haiku-5-5"
    OPENAI_VISION_MODEL: str = "gpt-6.1-terra"
    AZURE_DOCUMENT_INTELLIGENCE_MODEL: str = "prebuilt-layout"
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
    AUTH_MODE: Literal["jwt", "local"] = "jwt"
    AUTH_JWKS_URL: str | None = None
    AUTH_ISSUER: str | None = None
    AUTH_AUDIENCE: str | None = None
    LOCAL_DEMO_TOKEN: str | None = None
    LOCAL_DEMO_SUBJECT: str = "local-demo-user"
    LOCAL_DEMO_ROLES: str = "rag.admin"
    LOCAL_DEMO_DEPARTMENTS: str = "IT,Health,HR,Finance"
    CORS_ALLOWED_ORIGINS: str = ""
    RATE_LIMIT_REQUESTS: int = Field(default=120, ge=1, le=10000)
    RATE_LIMIT_WINDOW_SECONDS: int = Field(default=60, ge=1, le=3600)
    RATE_LIMIT_INGEST_REQUESTS: int = Field(default=20, ge=1, le=10000)
    RATE_LIMIT_CHAT_REQUESTS: int = Field(default=60, ge=1, le=10000)
    MAX_BULK_FILES: int = Field(default=20, ge=1, le=100)
    MAX_BULK_UPLOAD_BYTES: int = Field(default=500 * 1024 * 1024, ge=1 * 1024 * 1024, le=2 * 1024 * 1024 * 1024)
    AZURE_INGESTION_DEADLETTER_QUEUE_NAME: str = "document-ingestion-deadletter"
    INGESTION_QUEUE_SEND_RETRIES: int = Field(default=3, ge=1, le=10)
    INGESTION_QUEUE_CONTENTION_VISIBILITY_SECONDS: int = Field(default=30, ge=1, le=300)
    INGESTION_EMBEDDING_BATCH_SIZE: int = Field(default=64, ge=1, le=256)
    INGESTION_SEARCH_BATCH_SIZE: int = Field(default=100, ge=1, le=500)
    MALWARE_SCAN_ENABLED: bool = True
    MALWARE_SCAN_HOST: str = "127.0.0.1"
    MALWARE_SCAN_PORT: int = Field(default=3310, ge=1, le=65535)
    MALWARE_SCAN_TIMEOUT_SECONDS: float = Field(default=10.0, ge=1.0, le=120.0)
    SMTP_HOST: str | None = None
    SMTP_PORT: int = Field(default=587, ge=1, le=65535)
    SMTP_USERNAME: str | None = None
    SMTP_PASSWORD: str | None = None
    SMTP_FROM: str | None = None
    NOTIFICATION_EMAIL_TO: str | None = None
    SMTP_USE_TLS: bool = True

    @model_validator(mode="after")
    def validate_queue_timing(self):
        if self.INGESTION_QUEUE_LEASE_RENEW_INTERVAL_SECONDS >= self.INGESTION_QUEUE_VISIBILITY_TIMEOUT_SECONDS:
            raise ValueError("Queue lease renewal interval must be shorter than the visibility timeout.")
        if self.AUTH_MODE == "jwt" and not all((
            self.AUTH_JWKS_URL, self.AUTH_ISSUER, self.AUTH_AUDIENCE
        )):
            raise ValueError("JWT authentication requires AUTH_JWKS_URL, AUTH_ISSUER, and AUTH_AUDIENCE.")
        if self.AUTH_MODE == "local" and (
            not self.LOCAL_DEMO_TOKEN
            or len(self.LOCAL_DEMO_TOKEN) < 32
            or self.LOCAL_DEMO_TOKEN.startswith("REPLACE_WITH_")
        ):
            raise ValueError("Local authentication requires a unique LOCAL_DEMO_TOKEN of at least 32 characters.")
        if self.AUTH_MODE == "local" and (
            not self.LOCAL_DEMO_SUBJECT.strip() or not self.LOCAL_DEMO_ROLES.strip()
            or not self.LOCAL_DEMO_DEPARTMENTS.strip()
        ):
            raise ValueError("Local demo subject, roles, and departments must be configured.")
        if self.LLM_PROVIDER == "anthropic" and not self.ANTHROPIC_API_KEY:
            raise ValueError("ANTHROPIC_API_KEY is required when LLM_PROVIDER=anthropic.")
        if self.LLM_PROVIDER == "gemini" and not self.GEMINI_API_KEY:
            raise ValueError("GEMINI_API_KEY is required when LLM_PROVIDER=gemini.")
        if self.LLM_PROVIDER == "openai" and not self.OPENAI_API_KEY:
            raise ValueError("OPENAI_API_KEY is required when LLM_PROVIDER=openai.")
        if not self.GEMINI_API_KEY:
            raise ValueError("GEMINI_API_KEY is required for the configured Gemini embedding provider.")
        if not self.LLM_MODEL.strip() or not self.GEMINI_EMBEDDING_MODEL.strip():
            raise ValueError("LLM_MODEL and GEMINI_EMBEDDING_MODEL must not be empty.")
        if self.ARCHIVED_BLOB_ACCESS_TIER not in {"Hot", "Cool", "Cold", "Archive"}:
            raise ValueError("ARCHIVED_BLOB_ACCESS_TIER must be Hot, Cool, Cold, or Archive.")
        if not self.DOCUMENT_ARCHIVE_PREFIX.strip("/"):
            raise ValueError("DOCUMENT_ARCHIVE_PREFIX cannot be empty.")
        return self

    class Config:
        env_file = ".env"
        extra = "ignore"


settings = Settings()
