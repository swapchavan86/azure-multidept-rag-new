import pytest
from azure.core.exceptions import HttpResponseError

from backend.ingestion.document_lock import DocumentBlobLease, DocumentLockBusy


class LeaseConflict(HttpResponseError):
    def __init__(self):
        Exception.__init__(self, "Lease already present")

    @property
    def status_code(self):
        return 409


class FakeBlob:
    def upload_blob(self, data, overwrite=False):
        pass

    def acquire_lease(self, lease_duration):
        raise LeaseConflict()


class FakeBlobService:
    def get_blob_client(self, container, blob):
        return FakeBlob()


def test_existing_lease_is_classified_as_contention_not_processing_failure():
    lock = DocumentBlobLease(FakeBlobService(), "docs", "locks/doc.lock")
    with pytest.raises(DocumentLockBusy):
        lock.__enter__()
