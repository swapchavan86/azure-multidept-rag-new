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
    INGESTION_QUEUE_MAX_DEQUEUE_COUNT: int = 3

    class Config:
        env_file = ".env"
        extra = "ignore"

settings = Settings()
