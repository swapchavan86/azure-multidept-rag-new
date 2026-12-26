import logging
import threading
import time

import pytest
from azure.core.exceptions import ResourceExistsError

from backend.ingestion.document_lock import DocumentBlobLease


class FakeLease:
    def __init__(self):
        self.renewals = 0
        self.released = False
        self.fail_renewal = False

    def renew(self):
        if self.fail_renewal:
            raise RuntimeError("lease lost")
        self.renewals += 1

    def release(self):
        self.released = True


class FakeBlob:
    def __init__(self):
        self.exists = False
        self.lease = FakeLease()

    def upload_blob(self, content, overwrite=False):
        if self.exists and not overwrite:
            raise ResourceExistsError("already exists")
        self.exists = True

    def acquire_lease(self, lease_duration):
        assert lease_duration == 60
        return self.lease


class FakeBlobService:
    def __init__(self):
        self.blob = FakeBlob()

    def get_blob_client(self, container, blob):
        assert container == "documents"
        assert blob.endswith(".lock")
        return self.blob


def test_document_blob_lease_creates_lock_and_releases_lease():
    service = FakeBlobService()
    lock = DocumentBlobLease(service, "documents", "locks/a.lock", renew_interval=0.02)

    with lock:
        time.sleep(0.05)
        lock.ensure_owned()

    assert service.blob.exists
    assert service.blob.lease.renewals >= 1
    assert service.blob.lease.released
    assert not lock.lease_lost


def test_document_blob_lease_stops_promotion_after_renewal_failure():
    service = FakeBlobService()
    service.blob.lease.fail_renewal = True
    lock = DocumentBlobLease(service, "documents", "locks/a.lock",
                             renew_interval=0.02, logger=logging.getLogger("test"))

    with pytest.raises(RuntimeError, match="lock was lost"):
        with lock:
            time.sleep(0.05)
            lock.ensure_owned()

    assert lock.lease_lost
    assert service.blob.lease.released
