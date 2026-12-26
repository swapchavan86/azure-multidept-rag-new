import hashlib
import json
import time
import uuid
from datetime import datetime, timedelta, timezone
from azure.storage.queue import QueueClient
from azure.storage.queue import TextBase64EncodePolicy, TextBase64DecodePolicy
from azure.core.exceptions import ResourceExistsError, ResourceNotFoundError


class IngestionQueue:
    """Azure Queue Storage dispatcher with Blob Storage-backed job state."""
    def __init__(self, settings, blob_service, queue_client=None, deadletter_queue=None):
        self.settings = settings
        self.blob_service = blob_service
        self.queue = queue_client or QueueClient.from_connection_string(
            settings.AZURE_STORAGE_CONNECTION_STRING,
            settings.AZURE_INGESTION_QUEUE_NAME,
            message_encode_policy=TextBase64EncodePolicy(),
            message_decode_policy=TextBase64DecodePolicy(),
        )
        self.container = settings.AZURE_BLOB_CONTAINER_NAME
        self.deadletter_queue = deadletter_queue or (
            queue_client if queue_client is not None else QueueClient.from_connection_string(
                settings.AZURE_STORAGE_CONNECTION_STRING,
                getattr(settings, "AZURE_INGESTION_DEADLETTER_QUEUE_NAME",
                        "document-ingestion-deadletter"),
                message_encode_policy=TextBase64EncodePolicy(),
                message_decode_policy=TextBase64DecodePolicy(),
            )
        )

    def ensure_queue(self):
        try:
            self.queue.create_queue()
        except ResourceExistsError:
            pass
        if hasattr(self.deadletter_queue, "create_queue"):
            try:
                self.deadletter_queue.create_queue()
            except ResourceExistsError:
                pass

    def _status_blob(self, job_id: str):
        return self.blob_service.get_blob_client(
            container=self.container, blob=f"ingestion-status/{job_id}.json")

    def update_status(self, job_id: str, status: dict):
        current = self.get_status(job_id) or {}
        current.update(status)
        current["updated_at"] = datetime.now(timezone.utc).isoformat()
        self._status_blob(job_id).upload_blob(
            json.dumps(current, ensure_ascii=False), overwrite=True)

    def _dispatch(self, job_id: str, payload: dict) -> bool:
        retries = getattr(self.settings, "INGESTION_QUEUE_SEND_RETRIES", 3)
        for attempt in range(1, retries + 1):
            try:
                self.queue.send_message(json.dumps(payload))
                self.update_status(job_id, {
                    "status": "queued", "dispatch_state": "sent",
                    "dispatch_attempts": attempt, "last_dispatch_error": None,
                })
                return True
            except Exception as exc:
                self.update_status(job_id, {
                    "status": "queued", "dispatch_state": "pending",
                    "dispatch_attempts": attempt,
                    "last_dispatch_error": type(exc).__name__,
                })
                if attempt < retries:
                    time.sleep(min(2 ** (attempt - 1), 8))
        return False

    def recover_pending_dispatches(self, max_items: int = 100) -> int:
        """Recover jobs persisted to Blob but not successfully dispatched to Queue."""
        if max_items < 1:
            raise ValueError("max_items must be positive.")
        container_client = self.blob_service.get_container_client(self.container)
        recovered = 0
        for item in container_client.list_blobs(name_starts_with="ingestion-status/"):
            if recovered >= max_items:
                break
            try:
                job_id = item.name.rsplit("/", 1)[-1][:-5]
                status = json.loads(self._status_blob(job_id).download_blob().readall())
                payload = status.get("dispatch_payload")
                if status.get("status") != "queued" or status.get("dispatch_state") != "pending" or not payload:
                    continue
                if self._dispatch(status["job_id"], payload):
                    recovered += 1
            except (ResourceNotFoundError, json.JSONDecodeError, UnicodeDecodeError):
                continue
            except Exception:
                continue
        return recovered

    def dead_letter(self, message, reason: str, job_id: str | None = None):
        self.deadletter_queue.send_message(json.dumps({
            "original_message": message.content,
            "reason": reason,
            "job_id": job_id,
            "dequeue_count": message.dequeue_count,
            "dead_lettered_at": datetime.now(timezone.utc).isoformat(),
        }))

    def enqueue(self, content: bytes, filename: str, department: str,
                chunk_strategy: str = "recursive") -> dict:
        """Persist first, then dispatch with retry and recoverable outbox state."""
        content_hash = hashlib.sha256(content).hexdigest()
        idempotency_material = "\\0".join((department, filename, content_hash, chunk_strategy))
        idempotency_key = hashlib.sha256(idempotency_material.encode("utf-8")).hexdigest()
        job_id = str(uuid.uuid5(uuid.NAMESPACE_URL, idempotency_key))
        pending_blob = f"ingestion-pending/{job_id}/{filename}"
        payload = {
            "job_id": job_id, "blob_name": pending_blob, "filename": filename,
            "department": department, "chunk_strategy": chunk_strategy,
            "content_hash": content_hash, "idempotency_key": idempotency_key,
        }
        self.blob_service.get_blob_client(
            container=self.container, blob=pending_blob
        ).upload_blob(content, overwrite=True)
        status = {
            **payload, "status": "queued", "dispatch_state": "pending",
            "dispatch_attempts": 0, "dispatch_payload": payload,
        }
        try:
            self._status_blob(job_id).upload_blob(
                json.dumps(status, ensure_ascii=False), overwrite=False
            )
        except ResourceExistsError:
            existing = self.get_status(job_id) or status
            if existing.get("status") == "failed":
                existing.update({
                    "status": "queued", "dispatch_state": "pending",
                    "dispatch_attempts": 0, "dispatch_payload": payload,
                })
                self.update_status(job_id, existing)
            elif existing.get("status") in {"completed", "skipped", "rejected"}:
                return {
                    "status": existing["status"], "job_id": job_id,
                    "status_url": f"/api/ingest/status/{job_id}", "idempotent_replay": True,
                    "result": existing.get("result"),
                    "message": existing.get("message"),
                    "error": existing.get("error"),
                }
            elif existing.get("dispatch_state") == "sent":
                return {
                    "status": existing.get("status", "queued"), "job_id": job_id,
                    "status_url": f"/api/ingest/status/{job_id}", "idempotent_replay": True,
                }
        dispatched = self._dispatch(job_id, payload)
        return {
            "status": "queued", "job_id": job_id,
            "status_url": f"/api/ingest/status/{job_id}",
            "idempotent_replay": not dispatched,
            "dispatch_state": "sent" if dispatched else "pending",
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
