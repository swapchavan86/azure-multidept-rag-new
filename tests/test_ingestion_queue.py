import json
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from backend.ingestion.queueing import IngestionQueue

class FakeDownload:
    def __init__(self, data):
        self.data = data
    def readall(self):
        return self.data

class FakeBlob:
    def __init__(self, store, name):
        self.store = store
        self.name = name
        self.service = getattr(store, "service", None)
    def upload_blob(self, data, overwrite=False):
        self.store[self.name] = data.encode("utf-8") if isinstance(data, str) else data
        self.store_modified(self.name)

    def store_modified(self, name):
        self.service.modified[name] = datetime.now(timezone.utc)
    def download_blob(self):
        return FakeDownload(self.store[self.name])

class StoreDict(dict):
    pass


class FakeBlobService:
    def __init__(self):
        self.store = {}
    def get_blob_client(self, container, blob):
        return FakeBlob(self.store, blob)

class FakeQueue:
    def __init__(self):
        self.messages = []
    def send_message(self, message):
        self.messages.append(message)


def test_enqueue_persists_pending_file_status_and_queue_message():
    settings = SimpleNamespace(
        AZURE_STORAGE_CONNECTION_STRING="UseDevelopmentStorage=true",
        AZURE_INGESTION_QUEUE_NAME="document-ingestion",
        AZURE_BLOB_CONTAINER_NAME="documents",
    )
    blobs = FakeBlobService()
    queue = FakeQueue()
    dispatcher = IngestionQueue(settings, blobs, queue_client=queue)
    result = dispatcher.enqueue(b"file-content", "policy.pdf", "IT", "recursive")

    assert result["status"] == "queued"
    payload = json.loads(queue.messages[0])
    assert payload["job_id"] == result["job_id"]
    assert payload["filename"] == "policy.pdf"
    assert blobs.store[payload["blob_name"]] == b"file-content"
    assert dispatcher.get_status(result["job_id"])["status"] == "queued"


def test_invalid_job_id_returns_not_found_without_blob_lookup():
    settings = SimpleNamespace(
        AZURE_STORAGE_CONNECTION_STRING="UseDevelopmentStorage=true",
        AZURE_INGESTION_QUEUE_NAME="document-ingestion",
        AZURE_BLOB_CONTAINER_NAME="documents",
    )
    dispatcher = IngestionQueue(settings, FakeBlobService(), queue_client=FakeQueue())
    assert dispatcher.get_status("not-a-uuid") is None


def test_cleanup_removes_only_expired_terminal_status_blobs():
    settings = SimpleNamespace(
        AZURE_STORAGE_CONNECTION_STRING="UseDevelopmentStorage=true",
        AZURE_INGESTION_QUEUE_NAME="document-ingestion",
        AZURE_BLOB_CONTAINER_NAME="documents",
    )
    blobs = FakeBlobService()
    dispatcher = IngestionQueue(settings, blobs, queue_client=FakeQueue())
    old = datetime.now(timezone.utc) - timedelta(days=10)

    for name, state in [
        ("ingestion-status/old-completed.json", "completed"),
        ("ingestion-status/old-failed.json", "failed"),
        ("ingestion-status/old-processing.json", "processing"),
        ("ingestion-status/recent-completed.json", "completed"),
    ]:
        blobs.store[name] = json.dumps({"status": state}).encode("utf-8")
        blobs.modified[name] = old if "old-" in name else datetime.now(timezone.utc)

    removed = dispatcher.cleanup_expired_status(retention_days=7)

    assert removed == 2
    assert "ingestion-status/old-completed.json" not in blobs.store
    assert "ingestion-status/old-failed.json" not in blobs.store
    assert "ingestion-status/old-processing.json" in blobs.store
    assert "ingestion-status/recent-completed.json" in blobs.store
