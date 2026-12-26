import hashlib
import json
import uuid
from datetime import datetime, timedelta, timezone
from azure.storage.queue import QueueClient
from azure.storage.queue import TextBase64EncodePolicy, TextBase64DecodePolicy
from azure.core.exceptions import ResourceExistsError, ResourceNotFoundError


class IngestionQueue:
    """Azure Queue Storage dispatcher with Blob Storage-backed job state."""
    def __init__(self, settings, blob_service, queue_client=None):
        self.settings = settings
        self.blob_service = blob_service
        self.queue = queue_client or QueueClient.from_connection_string(
            settings.AZURE_STORAGE_CONNECTION_STRING,
            settings.AZURE_INGESTION_QUEUE_NAME,
            message_encode_policy=TextBase64EncodePolicy(),
            message_decode_policy=TextBase64DecodePolicy(),
        )
        self.container = settings.AZURE_BLOB_CONTAINER_NAME

    def ensure_queue(self):
        try:
            self.queue.create_queue()
        except ResourceExistsError:
            pass

    def _status_blob(self, job_id: str):
        return self.blob_service.get_blob_client(
            container=self.container, blob=f"ingestion-status/{job_id}.json")

    def update_status(self, job_id: str, status: dict):
        self._status_blob(job_id).upload_blob(
            json.dumps(status, ensure_ascii=False), overwrite=True)

    def enqueue(self, content: bytes, filename: str, department: str,
                chunk_strategy: str = "recursive") -> dict:
        """Enqueue an upload once per department, filename and exact content hash.

        Azure Queue Storage is at-least-once and has no native deduplication.
        A deterministic job ID plus a conditional status-blob create elects one
        dispatcher as the sender; concurrent/repeated requests reuse that job.
        """
        content_hash = hashlib.sha256(content).hexdigest()
        idempotency_material = "\0".join((department, filename, content_hash, chunk_strategy))
        idempotency_key = hashlib.sha256(idempotency_material.encode("utf-8")).hexdigest()
        job_id = str(uuid.uuid5(uuid.NAMESPACE_URL, idempotency_key))
        pending_blob = f"ingestion-pending/{job_id}/{filename}"
        status = {
            "job_id": job_id, "status": "queued", "filename": filename,
            "department": department, "content_hash": content_hash,
            "idempotency_key": idempotency_key,
        }
        self.blob_service.get_blob_client(
            container=self.container, blob=pending_blob
        ).upload_blob(content, overwrite=True)
        try:
            self._status_blob(job_id).upload_blob(
                json.dumps(status, ensure_ascii=False), overwrite=False
            )
        except ResourceExistsError:
            existing = self.get_status(job_id) or status
            return {
                "status": existing.get("status", "queued"), "job_id": job_id,
                "status_url": f"/api/ingest/status/{job_id}", "idempotent_replay": True,
            }
        try:
            self.queue.send_message(json.dumps({
                "job_id": job_id, "blob_name": pending_blob, "filename": filename,
                "department": department, "chunk_strategy": chunk_strategy,
                "content_hash": content_hash, "idempotency_key": idempotency_key,
            }))
        except Exception:
            self.update_status(job_id, {
                **status, "status": "failed", "error": "QueueDispatchFailed",
            })
            try:
                self.blob_service.get_blob_client(
                    container=self.container, blob=pending_blob
                ).delete_blob()
            except Exception:
                pass
            raise
        return {
            "status": "queued", "job_id": job_id,
            "status_url": f"/api/ingest/status/{job_id}", "idempotent_replay": False,
        }

    def get_status(self, job_id: str):
        try:
            uuid.UUID(job_id)
        except (ValueError, TypeError, AttributeError):
            return None
        try:
            raw = self._status_blob(job_id).download_blob().readall()
            return json.loads(raw)
        except ResourceNotFoundError:
            return None

    def cleanup_expired_status(self, retention_days=7, max_items=500):
        """Delete only old terminal job records; never purge active jobs."""
        if retention_days < 1:
            raise ValueError("retention_days must be at least 1.")
        if max_items < 1:
            raise ValueError("max_items must be at least 1.")
        cutoff = datetime.now(timezone.utc) - timedelta(days=retention_days)
        container_client = self.blob_service.get_container_client(self.container)
        removed = 0
        for item in container_client.list_blobs(name_starts_with="ingestion-status/"):
            if removed >= max_items:
                break
            modified = item.last_modified
            if modified is None:
                continue
            if modified.tzinfo is None:
                modified = modified.replace(tzinfo=timezone.utc)
            else:
                modified = modified.astimezone(timezone.utc)
            if modified >= cutoff:
                continue
            try:
                blob = self.blob_service.get_blob_client(
                    container=self.container, blob=item.name)
                status = json.loads(blob.download_blob().readall())
                if status.get("status") not in {"completed", "failed"}:
                    continue
                blob.delete_blob()
                removed += 1
            except (ResourceNotFoundError, json.JSONDecodeError, UnicodeDecodeError):
                continue
        return removed
