import json
import logging
import os
import time
import yaml
from backend.config import settings
from backend.ingestion.logging_config import configure_ingestion_logging
from backend.ingestion.queueing import IngestionQueue
from backend.ingestion.router import FallbackRouter
from backend.ingestion.service import DocumentIngestionService

configure_ingestion_logging()
logger = logging.getLogger("ingestion.worker")


def load_config():
    path = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(__file__))), "config.yaml")
    with open(path, "r", encoding="utf-8") as handle:
        return yaml.safe_load(handle) or {}


def run_worker():
    parser = FallbackRouter(load_config(), settings)
    service = DocumentIngestionService(parser=parser)
    dispatcher = IngestionQueue(settings, service.blob_service)
    dispatcher.ensure_queue()
    logger.info("ingestion_worker_started")

    while True:
        messages = list(dispatcher.queue.receive_messages(
            messages_per_page=1, visibility_timeout=3600))
        if not messages:
            time.sleep(5)
            continue

        for message in messages:
            payload = json.loads(message.content)
            job_id = payload["job_id"]
            pending_blob = service.blob_service.get_blob_client(
                container=settings.AZURE_BLOB_CONTAINER_NAME,
                blob=payload["blob_name"],
            )
            dispatcher.update_status(job_id, {
                "job_id": job_id,
                "status": "processing",
                "attempt": message.dequeue_count,
                "filename": payload["filename"],
                "department": payload["department"],
            })
            try:
                content = pending_blob.download_blob().readall()
                result = service.ingest(
                    content,
                    payload["filename"],
                    payload["department"],
                    payload.get("chunk_strategy", "recursive"),
                )
                dispatcher.update_status(job_id, {
                    "job_id": job_id,
                    "status": "completed",
                    "result": result,
                })
                dispatcher.queue.delete_message(message)
                pending_blob.delete_blob()
                logger.info("ingestion_job_completed", extra={"job_id": job_id})
            except Exception as exc:
                attempts = message.dequeue_count or 1
                max_attempts = settings.INGESTION_QUEUE_MAX_DEQUEUE_COUNT
                if attempts >= max_attempts:
                    dispatcher.update_status(job_id, {
                        "job_id": job_id,
                        "status": "failed",
                        "attempt": attempts,
                        "error": type(exc).__name__,
                    })
                    dispatcher.queue.delete_message(message)
                    try:
                        pending_blob.delete_blob()
                    except Exception:
                        logger.warning("pending_blob_cleanup_failed", extra={"job_id": job_id})
                else:
                    dispatcher.update_status(job_id, {
                        "job_id": job_id,
                        "status": "retrying",
                        "attempt": attempts,
                        "error": type(exc).__name__,
                    })
                logger.exception("ingestion_job_failed", extra={"job_id": job_id})


if __name__ == "__main__":
    run_worker()
