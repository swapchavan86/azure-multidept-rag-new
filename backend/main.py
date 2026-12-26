import logging
import os
import yaml
from fastapi import FastAPI, UploadFile, File, Form, HTTPException, Depends
from fastapi.responses import JSONResponse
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
from backend.rag_engine import classify_query_intent, execute_hybrid_search, generate_grounded_response
from backend.ingestion.router import FallbackRouter
from backend.ingestion.service import DocumentIngestionService
from backend.ingestion.preprocessing import validate_upload
from backend.ingestion.queueing import IngestionQueue
from backend.ingestion.logging_config import configure_ingestion_logging

configure_ingestion_logging()
logger = logging.getLogger("api.ingestion")
app = FastAPI(title="Enterprise Multi-Department RAG Backend")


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
    create_or_update_index()
    if queue_service:
        queue_service.ensure_queue()


@app.post("/api/ingest")
async def ingest_document(
    file: UploadFile = File(...),
    department: str = Form(...),
    chunk_strategy: str = Form("recursive"),
    identity: IdentityContext = Depends(get_identity),
):
    try:
        content = await file.read()
        filename = os.path.basename(file.filename or "upload")
        validate_upload(content, filename)
        department = normalize_department(department)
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
        return result
    except HTTPException:
        raise
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except Exception:
        logger.exception("Document ingestion failed")
        raise HTTPException(status_code=500, detail="Document ingestion failed. Check backend logs for the trace.")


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
    except PermissionError as exc:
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
