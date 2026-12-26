import logging
import os
import time
import yaml
from fastapi import FastAPI, UploadFile, File, Form, HTTPException, Depends
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from starlette.requests import Request
from backend.rate_limit import InMemoryRateLimiter
from backend.notifications import notify_api_error, notify_ingestion
from backend.observability import normalize_request_id
from starlette.concurrency import run_in_threadpool
from pydantic import BaseModel, Field, field_validator
from backend.departments import normalize_department
from backend.identity import (
    IdentityContext,
    authorize_chat_scope,
    authorize_department_read,
    authorize_ingestion,
    get_identity,
)
from backend.config import settings
from backend.azure_search import create_or_update_index
from backend.documents import list_indexed_documents
from backend.rag_engine import classify_query_intent, execute_hybrid_search, generate_grounded_response
from backend.ingestion.router import FallbackRouter
from backend.ingestion.service import DocumentIngestionService
from backend.ingestion.preprocessing import validate_upload, MAX_FILE_BYTES, DocumentValidationError
from backend.ingestion.malware import scan_content, MalwareDetected, MalwareScanUnavailable
from backend.ingestion.queueing import IngestionQueue
from backend.ingestion.logging_config import configure_ingestion_logging

configure_ingestion_logging()
logger = logging.getLogger("api.ingestion")
app = FastAPI(title="Enterprise Multi-Department RAG Backend")
app.state.ready = False
allowed_origins = [
    origin.strip() for origin in settings.CORS_ALLOWED_ORIGINS.split(",")
    if origin.strip()
]
if allowed_origins:
    app.add_middleware(
        CORSMiddleware,
        allow_origins=allowed_origins,
        allow_credentials=False,
        allow_methods=["GET", "POST"],
        allow_headers=["Authorization", "Content-Type", "X-Request-ID"],
        expose_headers=["X-Request-ID"],
    )

_rate_limiter = InMemoryRateLimiter(
    max_requests=settings.RATE_LIMIT_REQUESTS,
    window_seconds=settings.RATE_LIMIT_WINDOW_SECONDS,
)
_ingest_rate_limiter = InMemoryRateLimiter(
    max_requests=settings.RATE_LIMIT_INGEST_REQUESTS,
    window_seconds=settings.RATE_LIMIT_WINDOW_SECONDS,
)
_chat_rate_limiter = InMemoryRateLimiter(
    max_requests=settings.RATE_LIMIT_CHAT_REQUESTS,
    window_seconds=settings.RATE_LIMIT_WINDOW_SECONDS,
)


@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception):
    request_id = getattr(request.state, "request_id", "unknown")
    logger.exception(
        "unhandled_api_exception",
        extra={"request_id": request_id, "path": request.url.path},
    )
    return JSONResponse(
        status_code=500,
        content={"detail": "Internal server error", "request_id": request_id},
        headers={"X-Request-ID": request_id},
    )


@app.middleware("http")
async def api_security_middleware(request: Request, call_next):
    request_id = normalize_request_id(request.headers.get("X-Request-ID"))
    request.state.request_id = request_id
    started = time.perf_counter()
    if request.url.path.startswith("/api/"):
        client_ip = request.client.host if request.client else "unknown"
        limiter = (
            _ingest_rate_limiter if request.url.path.startswith("/api/ingest")
            else _chat_rate_limiter if request.url.path == "/api/chat"
            else _rate_limiter
        )
        allowed, retry_after = limiter.allow(f"{client_ip}:{request.url.path}")
        if not allowed:
            response = JSONResponse(
                status_code=429,
                content={"detail": "Rate limit exceeded. Retry later.",
                         "request_id": request_id},
                headers={"Retry-After": str(max(1, int(retry_after + 0.999)))},
            )
        else:
            response = await call_next(request)
    else:
        response = await call_next(request)

    if response.status_code in {429, 500}:
        notify_api_error(
            settings, status_code=response.status_code, path=request.url.path,
            request_id=request_id,
            detail="Rate limit exceeded" if response.status_code == 429 else "Unhandled API server error",
        )
    response.headers["X-Request-ID"] = request_id
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("Cache-Control", "no-store")
    logger.info(
        "http_request_completed",
        extra={
            "request_id": request_id,
            "method": request.method,
            "path": request.url.path,
            "status_code": response.status_code,
            "duration_ms": round((time.perf_counter() - started) * 1000, 2),
        },
    )
    return response


def load_ingestion_config():
    path = os.path.join(os.path.dirname(os.path.dirname(__file__)), "config.yaml")
    with open(path, "r", encoding="utf-8") as config_file:
        return yaml.safe_load(config_file) or {}


ingestion_router = FallbackRouter(load_ingestion_config(), settings)
ingestion_service = DocumentIngestionService(parser=ingestion_router)
queue_service = (
    IngestionQueue(settings, ingestion_service.blob_service)
    if settings.INGESTION_QUEUE_ENABLED else None
)


@app.on_event("startup")
async def startup_event():
    app.state.ready = False
    create_or_update_index()
    if queue_service:
        queue_service.ensure_queue()
    app.state.ready = True


@app.get("/health/live")
async def liveness():
    return {"status": "alive"}


@app.get("/health/ready")
async def readiness():
    if not app.state.ready:
        return JSONResponse(status_code=503, content={"status": "not_ready"})
    return {"status": "ready"}




@app.get("/api/me")
async def get_current_identity(identity: IdentityContext = Depends(get_identity)):
    return {
        "subject": identity.subject,
        "roles": sorted(identity.roles),
        "departments": sorted(identity.departments),
        "is_admin": identity.is_admin,
        "is_employee": identity.is_employee,
    }


@app.get("/api/documents")
async def get_indexed_documents(
    department: str = "All",
    identity: IdentityContext = Depends(get_identity),
):
    if identity.is_employee:
        raise HTTPException(status_code=403, detail="Document catalogue access is not available to general employees.")
    try:
        requested_department = normalize_department(department, allow_all=True)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if requested_department != "All":
        try:
            authorize_department_read(identity, requested_department)
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc

    documents = await run_in_threadpool(
        list_indexed_documents,
        settings,
        ingestion_service.blob_service,
        requested_department,
    )
    if requested_department == "All" and not identity.is_admin:
        documents = [
            item for item in documents
            if item["department"] in identity.departments
        ]
    return {"count": len(documents), "documents": documents}


@app.post("/api/ingest")
async def ingest_document(
    file: UploadFile = File(...),
    department: str = Form(...),
    chunk_strategy: str = Form("recursive"),
    identity: IdentityContext = Depends(get_identity),
):
    filename = os.path.basename(file.filename or "upload")
    notification_department = department or "unknown"
    try:
        content = await file.read(MAX_FILE_BYTES + 1)
        if len(content) > MAX_FILE_BYTES:
            raise HTTPException(status_code=413, detail=f"File exceeds the {MAX_FILE_BYTES // (1024 * 1024)} MB ingestion limit.")
        validate_upload(content, filename)
        if queue_service:
            scan_content(
                content, enabled=settings.MALWARE_SCAN_ENABLED,
                host=settings.MALWARE_SCAN_HOST, port=settings.MALWARE_SCAN_PORT,
                timeout=settings.MALWARE_SCAN_TIMEOUT_SECONDS,
            )
        if chunk_strategy not in {"recursive", "fixed", "heading"}:
            raise HTTPException(status_code=400, detail="Unsupported chunk strategy.")
        department = normalize_department(department)
        notification_department = department
        try:
            authorize_ingestion(identity, department)
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        if queue_service:
            if not department.strip():
                raise HTTPException(status_code=400, detail="Department is required.")
            queued = await run_in_threadpool(
                queue_service.enqueue, content, filename, department, chunk_strategy)
            return JSONResponse(status_code=202, content=queued)

        result = await run_in_threadpool(
            ingestion_service.ingest, content, filename, department, chunk_strategy)
        notify_ingestion(settings, filename=filename, department=department,
                         status="completed", detail=str(result))
        return result
    except HTTPException:
        raise
    except MalwareDetected as exc:
        notify_ingestion(settings, filename=filename, department=notification_department,
                         status="rejected", detail=str(exc))
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except MalwareScanUnavailable as exc:
        notify_ingestion(settings, filename=filename, department=notification_department,
                         status="failed", detail=f"Malware scanner unavailable: {exc}")
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except DocumentValidationError as exc:
        notify_ingestion(settings, filename=filename, department=notification_department,
                         status="skipped", detail=str(exc))
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except ValueError as exc:
        notify_ingestion(settings, filename=filename, department=notification_department,
                         status="skipped", detail=str(exc))
        raise HTTPException(status_code=400, detail=str(exc))
    except Exception:
        logger.exception("Document ingestion failed")
        raise HTTPException(status_code=500, detail="Document ingestion failed. Check backend logs for the trace.")


@app.post("/api/ingest/bulk")
async def ingest_bulk_documents(
    files: list[UploadFile] = File(...),
    department: str = Form(...),
    chunk_strategy: str = Form("recursive"),
    identity: IdentityContext = Depends(get_identity),
):
    if not files:
        raise HTTPException(status_code=400, detail="Select at least one document.")
    if len(files) > settings.MAX_BULK_FILES:
        raise HTTPException(status_code=413, detail=f"Bulk upload is limited to {settings.MAX_BULK_FILES} files.")
    if chunk_strategy not in {"recursive", "fixed", "heading"}:
        raise HTTPException(status_code=400, detail="Unsupported chunk strategy.")
    department = normalize_department(department)
    try:
        authorize_ingestion(identity, department)
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc

    total_bytes = 0
    seen_names = set()
    results = []
    for upload in files:
        filename = (upload.filename or "upload").rsplit("/", 1)[-1].rsplit("\\", 1)[-1]
        if filename.casefold() in seen_names:
            results.append({"filename": filename, "status": "skipped",
                            "message": "Duplicate filename in this bulk request."})
            continue
        seen_names.add(filename.casefold())
        try:
            content = await upload.read(MAX_FILE_BYTES + 1)
            if len(content) > MAX_FILE_BYTES:
                raise DocumentValidationError(
                    f"File exceeds the {MAX_FILE_BYTES // (1024 * 1024)} MB per-file limit."
                )
            total_bytes += len(content)
            if total_bytes > settings.MAX_BULK_UPLOAD_BYTES:
                raise DocumentValidationError(
                    f"Bulk request exceeds the {settings.MAX_BULK_UPLOAD_BYTES // (1024 * 1024)} MB total limit."
                )
            validate_upload(content, filename)
            if queue_service:
                scan_content(
                    content, enabled=settings.MALWARE_SCAN_ENABLED,
                    host=settings.MALWARE_SCAN_HOST, port=settings.MALWARE_SCAN_PORT,
                    timeout=settings.MALWARE_SCAN_TIMEOUT_SECONDS,
                )
                queued = await run_in_threadpool(
                    queue_service.enqueue, content, filename, department, chunk_strategy
                )
                results.append({**queued, "filename": filename})
                notify_ingestion(settings, filename=filename, department=department,
                                 status="queued", job_id=queued.get("job_id", ""))
            else:
                result = await run_in_threadpool(
                    ingestion_service.ingest, content, filename, department, chunk_strategy
                )
                results.append({"filename": filename, "status": "completed", "result": result})
                notify_ingestion(settings, filename=filename, department=department,
                                 status="completed", detail=str(result))
        except MalwareDetected as exc:
            results.append({"filename": filename, "status": "rejected", "message": str(exc)})
            notify_ingestion(settings, filename=filename, department=department,
                             status="rejected", detail=str(exc))
        except MalwareScanUnavailable as exc:
            results.append({"filename": filename, "status": "failed", "message": str(exc)})
            notify_ingestion(settings, filename=filename, department=department,
                             status="failed", detail=f"Malware scanner unavailable: {exc}")
        except DocumentValidationError as exc:
            results.append({"filename": filename, "status": "skipped", "message": str(exc)})
            notify_ingestion(settings, filename=filename, department=department,
                             status="skipped", detail=str(exc))
        except ValueError as exc:
            results.append({"filename": filename, "status": "skipped", "message": str(exc)})
        except Exception as exc:
            logger.exception("Bulk ingestion failed for %s", filename)
            results.append({"filename": filename, "status": "failed",
                            "message": "Ingestion failed; inspect backend logs."})
            notify_ingestion(settings, filename=filename, department=department,
                             status="failed", detail=f"{type(exc).__name__}: {exc}")
    return JSONResponse(
        status_code=202 if queue_service else 200,
        content={"status": "accepted" if queue_service else "completed", "jobs": results},
    )


@app.get("/api/ingest/status/bulk")
async def get_bulk_ingestion_status(
    job_ids: str,
    identity: IdentityContext = Depends(get_identity),
):
    if not queue_service:
        raise HTTPException(status_code=404, detail="Queue-based ingestion is disabled.")
    ids = [value.strip() for value in job_ids.split(",") if value.strip()]
    if not ids or len(ids) > settings.MAX_BULK_FILES:
        raise HTTPException(status_code=400, detail="Provide a valid set of bulk job IDs.")
    results = []
    for job_id in ids:
        status = await run_in_threadpool(queue_service.get_status, job_id)
        if status is None:
            results.append({"job_id": job_id, "status": "not_found"})
            continue
        try:
            authorize_department_read(identity, status.get("department", ""))
        except (PermissionError, ValueError):
            results.append({"job_id": job_id, "status": "forbidden"})
            continue
        results.append(status)
    return {"jobs": results}


@app.get("/api/ingest/status/{job_id}")
async def get_ingestion_status(
    job_id: str,
    identity: IdentityContext = Depends(get_identity),
):
    if not queue_service:
        raise HTTPException(status_code=404, detail="Queue-based ingestion is disabled.")
    status = await run_in_threadpool(queue_service.get_status, job_id)
    if status is None:
        raise HTTPException(status_code=404, detail="Ingestion job was not found.")
    try:
        authorize_department_read(identity, status.get("department", ""))
    except (PermissionError, ValueError) as exc:
        raise HTTPException(status_code=403, detail="Not authorized to view this ingestion job.") from exc
    return status


class ChatRequest(BaseModel):
    query: str = Field(min_length=1, max_length=4000)
    department: str = "All"

    @field_validator("query")
    @classmethod
    def validate_query(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized:
            raise ValueError("Query cannot be empty or whitespace.")
        return normalized

    @field_validator("department")
    @classmethod
    def validate_department(cls, value: str) -> str:
        return normalize_department(value, allow_all=True)


@app.post("/api/chat")
async def chat_endpoint(
    req: ChatRequest,
    identity: IdentityContext = Depends(get_identity),
):
    classification = classify_query_intent(req.query, req.department)
    try:
        classification["target_departments"] = authorize_chat_scope(
            identity, req.department, classification.get("target_departments", [])
        )
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    retrieved_docs = execute_hybrid_search(req.query, classification["target_departments"])
    answer = generate_grounded_response(req.query, retrieved_docs, classification)
    return {
        "answer": answer,
        "classification": classification,
        "sources": retrieved_docs
    }
