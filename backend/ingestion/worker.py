"""Resilient Azure Queue Storage ingestion worker."""

import json
import logging
import os
import threading
import time
import uuid

import yaml

from backend.config import settings
from backend.departments import normalize_department
from backend.ingestion.logging_config import configure_ingestion_logging
from backend.ingestion.lease import QueueMessageLease
from backend.ingestion.queueing import IngestionQueue
from backend.ingestion.preprocessing import DocumentValidationError
from backend.ingestion.malware import MalwareDetected
from backend.ingestion.document_lock import DocumentBlobLease, DocumentLockBusy
from backend.ingestion.router import FallbackRouter
from backend.ingestion.service import DocumentIngestionService
from backend.notifications import notify_ingestion

configure_ingestion_logging()
logger = logging.getLogger("ingestion.worker")
_ALLOWED_CHUNK_STRATEGIES = {"recursive", "fixed", "heading"}


def load_config():
    path = os.path.join(
        os.path.dirname(os.path.dirname(os.path.dirname(__file__))),
        "config.yaml",
    )
    with open(path, "r", encoding="utf-8") as handle:
        return yaml.safe_load(handle) or {}


def parse_message_content(content: str) -> dict:
    """Validate a queue payload before using any values to access Blob Storage."""
    try:
        payload = json.loads(content)
    except (TypeError, json.JSONDecodeError) as exc:
        raise ValueError("Queue message is not valid JSON.") from exc

    if not isinstance(payload, dict):
        raise ValueError("Queue message must contain a JSON object.")

    job_id = payload.get("job_id")
    try:
        canonical_job_id = str(uuid.UUID(job_id))
    except (ValueError, TypeError, AttributeError) as exc:
        raise ValueError("Queue message contains an invalid job_id.") from exc

    filename = payload.get("filename")
    blob_name = payload.get("blob_name")
    department = payload.get("department")
    strategy = payload.get("chunk_strategy", "recursive")

    if not isinstance(filename, str) or not filename.strip():
        raise ValueError("Queue message contains an invalid filename.")
    if filename in {".", ".."} or "/" in filename or "\\" in filename:
        raise ValueError("Queue filename must not contain path components.")
    if not isinstance(department, str):
        raise ValueError("Queue message contains an invalid department.")
    try:
        department = normalize_department(department)
    except ValueError as exc:
        raise ValueError("Queue message contains an unknown department.") from exc
    if not isinstance(strategy, str) or strategy not in _ALLOWED_CHUNK_STRATEGIES:
        raise ValueError("Queue message contains an unsupported chunk strategy.")

    expected_blob_name = f"ingestion-pending/{canonical_job_id}/{filename}"
    if blob_name != expected_blob_name:
        raise ValueError("Queue message references an unexpected pending Blob path.")

    return {
        "job_id": canonical_job_id,
        "blob_name": expected_blob_name,
        "filename": filename,
        "department": department,
        "chunk_strategy": strategy,
    }


def _safe_update_status(dispatcher, job_id: str, status: dict) -> None:
    try:
        dispatcher.update_status(job_id, status)
    except Exception:
        logger.exception("ingestion_job_status_update_failed", extra={"job_id": job_id})


def _cleanup_pending_blob(blob_client, job_id: str) -> None:
    try:
        blob_client.delete_blob()
    except Exception:
        logger.warning("pending_blob_cleanup_failed", extra={"job_id": job_id}, exc_info=True)


def _handle_poison_message(dispatcher, message, error: Exception, max_attempts: int) -> None:
    attempts = max(1, message.dequeue_count or 1)
    if attempts < max_attempts:
        logger.warning(
            "ingestion_poison_message_retrying",
            extra={"attempt": attempts, "error_type": type(error).__name__},
        )
        return

    job_id = None
    try:
        payload = json.loads(message.content)
        job_id = payload.get("job_id") if isinstance(payload, dict) else None
        if isinstance(job_id, str):
            try:
                job_id = str(uuid.UUID(job_id))
            except ValueError:
                job_id = None
        if job_id:
            _safe_update_status(dispatcher, job_id, {
                "job_id": job_id,
                "status": "failed",
                "attempt": attempts,
                "error": "InvalidQueueMessage",
            })
    except (TypeError, json.JSONDecodeError):
        pass

    try:
        dispatcher.dead_letter(message, type(error).__name__, job_id)
        dispatcher.queue.delete_message(message)
    except Exception:
        logger.exception("ingestion_poison_message_deadletter_failed")
        return

    logger.error(
        "ingestion_poison_message_discarded",
        extra={"attempt": attempts, "error_type": type(error).__name__},
    )


def process_message(dispatcher, service, message) -> None:
    """Process one message once per job; invalid documents are terminal skips."""
    try:
        payload = parse_message_content(message.content)
    except ValueError as exc:
        _handle_poison_message(
            dispatcher, message, exc, settings.INGESTION_QUEUE_MAX_DEQUEUE_COUNT
        )
        return

    job_id = payload["job_id"]
    pending_blob = service.blob_service.get_blob_client(
        container=settings.AZURE_BLOB_CONTAINER_NAME, blob=payload["blob_name"]
    )
    job_lock = DocumentBlobLease(
        service.blob_service, settings.AZURE_BLOB_CONTAINER_NAME,
        f"ingestion-job-locks/{job_id}.lock",
    )
    lease = QueueMessageLease(
        dispatcher.queue, message,
        visibility_timeout=settings.INGESTION_QUEUE_VISIBILITY_TIMEOUT_SECONDS,
        renew_interval=settings.INGESTION_QUEUE_LEASE_RENEW_INTERVAL_SECONDS,
        logger=logger,
    )

    try:
        with job_lock:
            current = dispatcher.get_status(job_id) or {}
            if current.get("status") in {"completed", "skipped", "rejected"}:
                dispatcher.queue.delete_message(message)
                _cleanup_pending_blob(pending_blob, job_id)
                return

            with lease:
                dispatcher.update_status(job_id, {
                    "job_id": job_id,
                    "status": "processing",
                    "attempt": message.dequeue_count,
                    "filename": payload["filename"],
                    "department": payload["department"],
                })
                content = pending_blob.download_blob().readall()
                result = service.ingest(
                    content, payload["filename"], payload["department"],
                    payload["chunk_strategy"],
                )

            if lease.lease_lost:
                logger.error("ingestion_job_lease_lost", extra={"job_id": job_id})
                return

            dispatcher.update_status(job_id, {
                "job_id": job_id, "status": "completed", "result": result,
            })
            notify_ingestion(settings, filename=payload["filename"],
                             department=payload["department"], status="completed",
                             detail=str(result), job_id=job_id)
            dispatcher.queue.delete_message(lease.message)
            _cleanup_pending_blob(pending_blob, job_id)
            logger.info("ingestion_job_completed", extra={"job_id": job_id})

    except DocumentLockBusy:
        try:
            deferred_message = lease.message
            dispatcher.queue.update_message(
                deferred_message.id,
                pop_receipt=deferred_message.pop_receipt,
                visibility_timeout=settings.INGESTION_QUEUE_CONTENTION_VISIBILITY_SECONDS,
            )
        except Exception:
            logger.exception("ingestion_lock_contention_visibility_update_failed",
                             extra={"job_id": job_id})
        logger.info("ingestion_job_deferred_due_to_lock", extra={"job_id": job_id})
    except (DocumentValidationError, MalwareDetected) as exc:
        state = "rejected" if isinstance(exc, MalwareDetected) else "skipped"
        dispatcher.update_status(job_id, {
            "job_id": job_id, "status": state,
            "error": type(exc).__name__, "message": str(exc),
        })
        notify_ingestion(settings, filename=payload["filename"],
                         department=payload["department"], status=state,
                         detail=str(exc), job_id=job_id)
        try:
            dispatcher.dead_letter(lease.message, type(exc).__name__, job_id)
            dispatcher.queue.delete_message(lease.message)
            _cleanup_pending_blob(pending_blob, job_id)
        except Exception:
            logger.exception("ingestion_validation_deadletter_failed", extra={"job_id": job_id})

    except Exception as exc:
        if lease.lease_lost:
            logger.error("ingestion_job_abandoned_after_lease_loss", extra={"job_id": job_id})
            return
        attempts = max(1, message.dequeue_count or 1)
        terminal = attempts >= settings.INGESTION_QUEUE_MAX_DEQUEUE_COUNT
        _safe_update_status(dispatcher, job_id, {
            "job_id": job_id, "status": "failed" if terminal else "retrying",
            "attempt": attempts, "error": type(exc).__name__,
        })
        if terminal:
            notify_ingestion(settings, filename=payload["filename"],
                             department=payload["department"], status="failed",
                             detail=f"{type(exc).__name__}: {exc}", job_id=job_id)
            try:
                dispatcher.dead_letter(lease.message, type(exc).__name__, job_id)
                dispatcher.queue.delete_message(lease.message)
            except Exception:
                logger.exception("ingestion_terminal_message_deadletter_failed",
                                 extra={"job_id": job_id})
                return
            _cleanup_pending_blob(pending_blob, job_id)
        logger.exception("ingestion_job_failed", extra={"job_id": job_id})


def run_worker(stop_event: threading.Event | None = None, poll_interval: float = 5.0):
    """Run until stop_event is set; callers may use this for graceful shutdown."""
    if poll_interval <= 0:
        raise ValueError("poll_interval must be positive.")

    stop_event = stop_event or threading.Event()
    parser = FallbackRouter(load_config(), settings)
    service = DocumentIngestionService(parser=parser)
    dispatcher = IngestionQueue(settings, service.blob_service)
    dispatcher.ensure_queue()
    last_cleanup = 0.0
    logger.info("ingestion_worker_started")

    while not stop_event.is_set():
        now = time.monotonic()
        if now - last_cleanup >= settings.INGESTION_STATUS_CLEANUP_INTERVAL_SECONDS:
            try:
                removed = dispatcher.cleanup_expired_status(
                    retention_days=settings.INGESTION_STATUS_RETENTION_DAYS,
                )
                logger.info(
                    "ingestion_status_cleanup_completed",
                    extra={"removed": removed},
                )
            except Exception:
                logger.exception("ingestion_status_cleanup_failed")
            last_cleanup = now

        try:
            dispatcher.recover_pending_dispatches(max_items=100)
            messages = list(dispatcher.queue.receive_messages(
                messages_per_page=1,
                visibility_timeout=settings.INGESTION_QUEUE_VISIBILITY_TIMEOUT_SECONDS,
            ))
        except Exception:
            logger.exception("ingestion_queue_receive_failed")
            stop_event.wait(poll_interval)
            continue

        if not messages:
            stop_event.wait(poll_interval)
            continue

        for message in messages:
            if stop_event.is_set():
                break
            try:
                process_message(dispatcher, service, message)
            except Exception:
                # A failed message must not terminate the worker process.
                logger.exception("ingestion_worker_message_unhandled")


if __name__ == "__main__":
    run_worker()
