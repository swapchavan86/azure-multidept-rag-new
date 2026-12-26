"""Per-document distributed lock backed by an Azure Blob lease."""

import logging
import threading

from azure.core.exceptions import HttpResponseError, ResourceExistsError


class DocumentLockBusy(RuntimeError):
    """Another worker currently owns the document/job lease."""


class DocumentBlobLease:
    """Acquire and renew a finite Azure Blob lease for one document identity."""

    def __init__(self, blob_service, container: str, blob_name: str,
                 renew_interval: int = 20, logger=None):
        if renew_interval <= 0 or renew_interval >= 60:
            raise ValueError("renew_interval must be positive and shorter than the 60-second lease.")
        self.blob = blob_service.get_blob_client(container=container, blob=blob_name)
        self.renew_interval = renew_interval
        self.logger = logger or logging.getLogger(__name__)
        self.lease = None
        self.lease_lost = False
        self._stop = threading.Event()
        self._thread = None

    def __enter__(self):
        try:
            self.blob.upload_blob(b"", overwrite=False)
        except ResourceExistsError:
            pass
        try:
            self.lease = self.blob.acquire_lease(lease_duration=60)
        except HttpResponseError as exc:
            error_code = getattr(exc, "error_code", None)
            if exc.status_code == 409 or error_code == "LeaseAlreadyPresent":
                raise DocumentLockBusy("Document is already being processed.") from exc
            raise
        self._thread = threading.Thread(
            target=self._renew_loop, name="document-blob-lease", daemon=True
        )
        self._thread.start()
        return self

    def _renew_loop(self):
        while not self._stop.wait(self.renew_interval):
            try:
                self.lease.renew()
            except Exception:
                self.lease_lost = True
                self.logger.exception("document_lock_lease_renewal_failed")
                self._stop.set()
                return

    def ensure_owned(self):
        if self.lease_lost:
            raise RuntimeError("Document ingestion lock was lost; promotion was stopped.")

    def __exit__(self, exc_type, exc_value, traceback):
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=max(1, self.renew_interval + 1))
        if self.lease is not None:
            try:
                self.lease.release()
            except Exception:
                if exc_type is None:
                    raise
                self.logger.exception("document_lock_lease_release_failed")
        return False
