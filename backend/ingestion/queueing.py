import json
import uuid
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
        job_id = str(uuid.uuid4())
        pending_blob = f"ingestion-pending/{job_id}/{filename}"
        self.blob_service.get_blob_client(
            container=self.container, blob=pending_blob
        ).upload_blob(content, overwrite=True)
        self.update_status(job_id, {
            "job_id": job_id,
            "status": "queued",
            "filename": filename,
            "department": department,
        })
        self.queue.send_message(json.dumps({
            "job_id": job_id,
            "blob_name": pending_blob,
            "filename": filename,
            "department": department,
            "chunk_strategy": chunk_strategy,
        }))
        return {"status": "queued", "job_id": job_id, "status_url": f"/api/ingest/status/{job_id}"}

    def get_status(self, job_id: str):
        try:
            uuid.UUID(job_id)
        except ValueError:
            return None
        try:
            raw = self._status_blob(job_id).download_blob().readall()
            return json.loads(raw)
        except ResourceNotFoundError:
            return None
