import logging
import os
import yaml
from fastapi import FastAPI, UploadFile, File, Form, HTTPException
from starlette.concurrency import run_in_threadpool
from pydantic import BaseModel
from backend.config import settings
from backend.azure_search import create_or_update_index
from backend.rag_engine import classify_query_intent, execute_hybrid_search, generate_grounded_response
from backend.ingestion.router import FallbackRouter
from backend.ingestion.service import DocumentIngestionService
from backend.ingestion.preprocessing import validate_upload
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


@app.on_event("startup")
async def startup_event():
    create_or_update_index()


@app.post("/api/ingest")
async def ingest_document(
    file: UploadFile = File(...),
    department: str = Form(...),
    chunk_strategy: str = Form("recursive")
):
    try:
        content = await file.read()
        filename = os.path.basename(file.filename or "upload")
        validate_upload(content, filename)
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


class ChatRequest(BaseModel):
    query: str
    department: str = "All"


@app.post("/api/chat")
async def chat_endpoint(req: ChatRequest):
    classification = classify_query_intent(req.query, req.department)
    retrieved_docs = execute_hybrid_search(req.query, classification.get("target_departments", []))
    answer = generate_grounded_response(req.query, retrieved_docs, classification)
    return {
        "answer": answer,
        "classification": classification,
        "sources": retrieved_docs
    }
