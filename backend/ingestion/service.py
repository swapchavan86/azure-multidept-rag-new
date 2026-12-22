import logging
from azure.storage.blob import BlobServiceClient
from azure.search.documents import SearchClient
from azure.core.credentials import AzureKeyCredential
from google import genai
from google.genai import types
from backend.chunking import process_document_chunks
from backend.config import settings
from backend.ingestion.adapter import to_legacy_pages
from backend.ingestion.preprocessing import validate_upload
from backend.ingestion.router import FallbackRouter

logger = logging.getLogger("api.ingestion")


class DocumentIngestionService:
    """Shared ingestion implementation used by synchronous API and queue worker."""
    def __init__(self, app_settings=settings, parser=None):
        self.settings = app_settings
        self.blob_service = BlobServiceClient.from_connection_string(
            app_settings.AZURE_STORAGE_CONNECTION_STRING)
        self.gemini_client = genai.Client(api_key=app_settings.GEMINI_API_KEY)
        self.parser = parser

    def ingest(self, content: bytes, filename: str, department: str,
               chunk_strategy: str = "recursive") -> dict:
        filename = filename.rsplit("/", 1)[-1].rsplit("\\", 1)[-1]
        validate_upload(content, filename)
        if not department.strip():
            raise ValueError("Department is required.")
        if self.parser is None:
            raise RuntimeError("Ingestion parser has not been configured.")

        extracted_document = self.parser.parse(content, filename)
        extracted_pages = to_legacy_pages(extracted_document)
        if not extracted_pages:
            raise ValueError("Document yielded no indexable text.")

        blob_path = f"{department}/{filename}"
        blob_client = self.blob_service.get_blob_client(
            container=self.settings.AZURE_BLOB_CONTAINER_NAME, blob=blob_path)
        blob_client.upload_blob(content, overwrite=True)

        chunks = process_document_chunks(extracted_pages, department, filename, chunk_strategy)
        if not chunks:
            raise ValueError("Document yielded no indexable chunks.")

        texts_to_embed = [chunk["content"] for chunk in chunks]
        response = self.gemini_client.models.embed_content(
            model="gemini-embedding-001",
            contents=texts_to_embed,
            config=types.EmbedContentConfig(output_dimensionality=768),
        )
        if not response.embeddings or len(response.embeddings) != len(chunks):
            raise RuntimeError("Embedding provider returned an unexpected number of vectors.")
        for index, embedding in enumerate(response.embeddings):
            chunks[index]["content_vector"] = embedding.values

        search_client = SearchClient(
            endpoint=self.settings.AZURE_SEARCH_ENDPOINT,
            index_name=self.settings.AZURE_SEARCH_INDEX_NAME,
            credential=AzureKeyCredential(self.settings.AZURE_SEARCH_ADMIN_KEY),
        )
        results = search_client.upload_documents(documents=chunks)
        failed = [item for item in results if not item.succeeded]
        if failed:
            raise RuntimeError(f"{len(failed)} Azure AI Search document uploads failed.")

        return {
            "status": "success",
            "filename": filename,
            "department": department,
            "chunks_indexed": len(chunks),
            "provider_used": extracted_document.provider_used,
            "fallback_triggered": extracted_document.fallback_triggered,
            "extraction_confidence": extracted_document.confidence,
            "warnings": extracted_document.warnings,
        }
