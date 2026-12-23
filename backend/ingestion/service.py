import hashlib
import logging
import re
from datetime import datetime, timezone
from pathlib import PurePosixPath

from azure.core.credentials import AzureKeyCredential
from azure.core.exceptions import ResourceNotFoundError
from azure.search.documents import SearchClient
from azure.storage.blob import BlobServiceClient
from google import genai
from google.genai import types

from backend.chunking import process_document_chunks
from backend.config import settings
from backend.ingestion.adapter import to_legacy_pages
from backend.ingestion.preprocessing import validate_upload

logger = logging.getLogger("api.ingestion")


class DocumentIngestionService:
    """Shared ingestion implementation used by synchronous API and queue worker."""

    def __init__(self, app_settings=settings, parser=None):
        self.settings = app_settings
        self.blob_service = BlobServiceClient.from_connection_string(
            app_settings.AZURE_STORAGE_CONNECTION_STRING)
        self.gemini_client = genai.Client(api_key=app_settings.GEMINI_API_KEY)
        self.parser = parser

    def _active_blob(self, department: str, filename: str):
        return self.blob_service.get_blob_client(
            container=self.settings.AZURE_BLOB_CONTAINER_NAME,
            blob=f"{department}/{filename}",
        )

    def _archive_previous_blob(self, active_blob, department: str, filename: str,
                               previous_hash: str) -> str | None:
        try:
            old_content = active_blob.download_blob().readall()
        except ResourceNotFoundError:
            return None

        timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        safe_name = PurePosixPath(filename).name
        archive_name = (
            f"{self.settings.DOCUMENT_ARCHIVE_PREFIX.strip('/')}/{department}/"
            f"{safe_name}/{timestamp}_{previous_hash[:12]}_{safe_name}"
        )
        archive_blob = self.blob_service.get_blob_client(
            container=self.settings.AZURE_BLOB_CONTAINER_NAME,
            blob=archive_name,
        )
        archive_blob.upload_blob(
            old_content,
            overwrite=False,
            metadata={
                "content_sha256": previous_hash,
                "archived_at": timestamp,
                "original_filename": safe_name,
                "department": department,
            },
        )
        archive_blob.set_standard_blob_tier(
            self.settings.ARCHIVED_BLOB_ACCESS_TIER
        )
        return archive_name

    def ingest(self, content: bytes, filename: str, department: str,
               chunk_strategy: str = "recursive") -> dict:
        filename = filename.rsplit("/", 1)[-1].rsplit("\\", 1)[-1]
        validate_upload(content, filename)
        if not department.strip():
            raise ValueError("Department is required.")
        if self.parser is None:
            raise RuntimeError("Ingestion parser has not been configured.")

        content_hash = hashlib.sha256(content).hexdigest()
        active_blob = self._active_blob(department, filename)
        previous_hash = None
        try:
            properties = active_blob.get_blob_properties()
            previous_hash = (properties.metadata or {}).get("content_sha256")
            if previous_hash is None:
                previous_hash = hashlib.sha256(active_blob.download_blob().readall()).hexdigest()
            if previous_hash == content_hash:
                return {
                    "status": "unchanged",
                    "filename": filename,
                    "department": department,
                    "content_hash": content_hash,
                    "chunks_indexed": 0,
                    "message": "The uploaded content matches the active document. Re-indexing was skipped.",
                }
        except ResourceNotFoundError:
            previous_hash = None

        extracted_document = self.parser.parse(content, filename)
        extracted_pages = to_legacy_pages(extracted_document)
        if not extracted_pages:
            raise ValueError("Document yielded no indexable text.")

        chunks = process_document_chunks(
            extracted_pages, department, filename, chunk_strategy, content_hash
        )
        if not chunks:
            raise ValueError("Document yielded no indexable chunks.")

        response = self.gemini_client.models.embed_content(
            model="gemini-embedding-001",
            contents=[chunk["content"] for chunk in chunks],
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
        escaped_department = department.replace("'", "''")
        escaped_filename = filename.replace("'", "''")
        existing = list(search_client.search(
            search_text="*",
            filter=f"department eq '{escaped_department}' and source_file eq '{escaped_filename}'",
            select=["id", "content_hash"],
        ))
        existing_ids = {item["id"] for item in existing}

        # Stage the new version as inactive. It is not visible to RAG until the source
        # file has been archived (if needed) and the active Blob has been replaced.
        results = search_client.upload_documents(documents=chunks)
        failed = [item for item in results if not item.succeeded]
        if failed:
            raise RuntimeError(f"{len(failed)} Azure AI Search document uploads failed.")

        archive_path = None
        try:
            if previous_hash:
                archive_path = self._archive_previous_blob(
                    active_blob, department, filename, previous_hash
                )
            active_blob.upload_blob(
                content,
                overwrite=True,
                metadata={
                    "content_sha256": content_hash,
                    "document_version": content_hash[:16],
                    "department": department,
                    "original_filename": filename,
                },
            )
        except Exception:
            # The previous active Blob remains untouched if archive creation fails.
            # Staged chunks remain inactive and therefore cannot enter RAG responses.
            logger.exception("document_version_promotion_failed",
                             extra={"filename": filename, "department": department})
            raise

        # Deactivate previous chunks before activating the new version. Search indexing
        # is not transactional; this ordering avoids mixing old and new policy chunks.
        old_ids = existing_ids - {chunk["id"] for chunk in chunks}
        if old_ids:
            deactivation = search_client.merge_documents(
                documents=[{"id": item_id, "is_active": False} for item_id in old_ids]
            )
            failures = [item for item in deactivation if not item.succeeded]
            if failures:
                raise RuntimeError(
                    f"New Blob version is stored, but {len(failures)} old Search chunks "
                    "could not be deactivated. Re-run ingestion to reconcile versions."
                )

        activation = search_client.merge_documents(
            documents=[{"id": chunk["id"], "is_active": True} for chunk in chunks]
        )
        activation_failures = [item for item in activation if not item.succeeded]
        if activation_failures:
            raise RuntimeError(
                f"New Blob version is stored, but {len(activation_failures)} new Search "
                "chunks could not be activated. Re-run ingestion to reconcile versions."
            )

        # Remove obsolete chunks only after the new version is active.
        if old_ids:
            delete_results = search_client.delete_documents(
                documents=[{"id": item_id} for item_id in old_ids]
            )
            delete_failures = [item for item in delete_results if not item.succeeded]
            if delete_failures:
                logger.warning(
                    "stale_document_chunks_cleanup_incomplete",
                    extra={"filename": filename, "department": department,
                           "failed_count": len(delete_failures)},
                )

        return {
            "status": "success",
            "filename": filename,
            "department": department,
            "content_hash": content_hash,
            "document_version": content_hash[:16],
            "previous_version_archived": archive_path is not None,
            "archive_blob": archive_path,
            "archive_access_tier": self.settings.ARCHIVED_BLOB_ACCESS_TIER if archive_path else None,
            "chunks_indexed": len(chunks),
            "provider_used": extracted_document.provider_used,
            "fallback_triggered": extracted_document.fallback_triggered,
            "extraction_confidence": extracted_document.confidence,
            "warnings": extracted_document.warnings,
        }
