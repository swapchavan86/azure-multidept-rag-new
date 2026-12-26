import json
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest
from azure.core.exceptions import ResourceExistsError

from backend.ingestion.queueing import IngestionQueue


class FakeDownload:
    def __init__(self, data):
        self.data = data

    def readall(self):
        return self.data


class FakeBlob:
    def __init__(self, service, name):
        self.service = service
        self.name = name

    def upload_blob(self, data, overwrite=False):
        if self.name in self.service.store and not overwrite:
            raise ResourceExistsError("Blob already exists")
        self.service.store[self.name] = (
            data.encode("utf-8") if isinstance(data, str) else data
        )
        self.service.modified[self.name] = datetime.now(timezone.utc)

    def download_blob(self):
        return FakeDownload(self.service.store[self.name])

    def delete_blob(self):
        self.service.store.pop(self.name, None)
        self.service.modified.pop(self.name, None)


class FakeContainer:
    def __init__(self, service):
        self.service = service

    def list_blobs(self, name_starts_with):
        return [
            SimpleNamespace(name=name, last_modified=modified)
            for name, modified in self.service.modified.items()
            if name.startswith(name_starts_with)
        ]


class FakeBlobService:
    def __init__(self):
        self.store = {}
        self.modified = {}

    def get_blob_client(self, container, blob):
        return FakeBlob(self, blob)

    def get_container_client(self, container):
        return FakeContainer(self)


class FakeQueue:
    def __init__(self):
        self.messages = []
        self.failures_remaining = 0

    def send_message(self, message):
        if self.failures_remaining:
            self.failures_remaining -= 1
            raise RuntimeError("temporary queue outage")
        self.messages.append(message)


def _dispatcher(blobs=None):
    settings = SimpleNamespace(
        AZURE_STORAGE_CONNECTION_STRING="UseDevelopmentStorage=true",
        AZURE_INGESTION_QUEUE_NAME="document-ingestion",
        AZURE_BLOB_CONTAINER_NAME="documents",
    )
    return IngestionQueue(settings, blobs or FakeBlobService(), queue_client=FakeQueue())


def test_enqueue_persists_pending_file_status_and_queue_message():
    blobs = FakeBlobService()
    dispatcher = _dispatcher(blobs)
    result = dispatcher.enqueue(b"file-content", "policy.pdf", "IT", "recursive")

    assert result["status"] == "queued"
    assert result["idempotent_replay"] is False
    payload = json.loads(dispatcher.queue.messages[0])
    assert payload["job_id"] == result["job_id"]
    assert payload["filename"] == "policy.pdf"
    assert payload["content_hash"]
    assert payload["idempotency_key"]
    assert blobs.store[payload["blob_name"]] == b"file-content"
    assert dispatcher.get_status(result["job_id"])["status"] == "queued"


def test_identical_upload_reuses_job_and_dispatches_only_once():
    blobs = FakeBlobService()
    dispatcher = _dispatcher(blobs)

    first = dispatcher.enqueue(b"same-content", "policy.pdf", "IT", "recursive")
    replay = dispatcher.enqueue(b"same-content", "policy.pdf", "IT", "recursive")

    assert replay["job_id"] == first["job_id"]
    assert replay["idempotent_replay"] is True
    assert replay["status"] == "queued"
    assert len(dispatcher.queue.messages) == 1


def test_changed_content_creates_a_distinct_job():
    dispatcher = _dispatcher()

    first = dispatcher.enqueue(b"version-one", "policy.pdf", "IT", "recursive")
    second = dispatcher.enqueue(b"version-two", "policy.pdf", "IT", "recursive")

    assert first["job_id"] != second["job_id"]
    assert len(dispatcher.queue.messages) == 2


def test_same_content_in_another_department_is_a_distinct_job():
    dispatcher = _dispatcher()

    first = dispatcher.enqueue(b"same-content", "policy.pdf", "IT", "recursive")
    second = dispatcher.enqueue(b"same-content", "policy.pdf", "HR", "recursive")

    assert first["job_id"] != second["job_id"]
    assert len(dispatcher.queue.messages) == 2


def test_same_content_with_different_chunk_strategy_is_a_distinct_job():
    dispatcher = _dispatcher()

    first = dispatcher.enqueue(b"same-content", "policy.pdf", "IT", "recursive")
    second = dispatcher.enqueue(b"same-content", "policy.pdf", "IT", "fixed")

    assert first["job_id"] != second["job_id"]
    assert len(dispatcher.queue.messages) == 2


def test_invalid_job_id_returns_not_found_without_blob_lookup():
    dispatcher = _dispatcher()
    assert dispatcher.get_status("not-a-uuid") is None


def test_cleanup_removes_only_expired_terminal_status_blobs():
    blobs = FakeBlobService()
    dispatcher = _dispatcher(blobs)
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



def test_queue_dispatch_retries_transient_send_failures():
    dispatcher = _dispatcher()
    dispatcher.queue.failures_remaining = 1

    result = dispatcher.enqueue(b"retry-content", "policy.pdf", "IT", "recursive")

    assert result["dispatch_state"] == "sent"
    assert len(dispatcher.queue.messages) == 1
    status = dispatcher.get_status(result["job_id"])
    assert status["dispatch_state"] == "sent"
    assert status["dispatch_attempts"] == 2


def test_pending_outbox_dispatch_is_recovered_by_worker_poll():
    dispatcher = _dispatcher()
    dispatcher.queue.failures_remaining = 3

    result = dispatcher.enqueue(b"recover-content", "policy.pdf", "IT", "recursive")
    assert result["dispatch_state"] == "pending"
    assert dispatcher.queue.messages == []

    recovered = dispatcher.recover_pending_dispatches(max_items=10)

    assert recovered == 1
    assert len(dispatcher.queue.messages) == 1
    assert dispatcher.get_status(result["job_id"])["dispatch_state"] == "sent"
