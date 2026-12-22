import logging
import os
import yaml
from fastapi import FastAPI, UploadFile, File, Form, HTTPException
from azure.storage.blob import BlobServiceClient
from azure.search.documents import SearchClient
from azure.core.credentials import AzureKeyCredential
from google import genai
from google.genai import types
from backend.config import settings
from backend.chunking import process_document_chunks
from backend.azure_search import create_or_update_index
from pydantic import BaseModel
from backend.rag_engine import classify_query_intent, execute_hybrid_search, generate_grounded_response
from backend.ingestion.router import FallbackRouter
from backend.ingestion.adapter import to_legacy_pages
from backend.ingestion.preprocessing import validate_upload

from backend.ingestion.logging_config import configure_ingestion_logging

configure_ingestion_logging()
logger = logging.getLogger("api.ingestion")
app = FastAPI(title="Enterprise Multi-Department RAG Backend")

blob_service = BlobServiceClient.from_connection_string(settings.AZURE_STORAGE_CONNECTION_STRING)
gemini_client = genai.Client(api_key=settings.GEMINI_API_KEY)

def load_ingestion_config():
    path = os.path.join(os.path.dirname(os.path.dirname(__file__)), "config.yaml")
    with open(path, "r", encoding="utf-8") as config_file:
        return yaml.safe_load(config_file) or {}

ingestion_router = FallbackRouter(load_ingestion_config(), settings)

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
        if not department.strip():
            raise HTTPException(status_code=400, detail="Department is required.")

        # 1. Extract structured content; the adapter preserves chunking.py's legacy contract.
        extracted_document = ingestion_router.parse(content, filename)
        extracted_pages = to_legacy_pages(extracted_document)
        if not extracted_pages:
            raise HTTPException(status_code=400, detail="Document yielded no indexable text.")

        # 2. Store the original binary in Azure Blob Storage.
        blob_path = f"{department}/{filename}"
        blob_client = blob_service.get_blob_client(
            container=settings.AZURE_BLOB_CONTAINER_NAME, blob=blob_path)
        blob_client.upload_blob(content, overwrite=True)

        # 3. Keep the existing chunking strategy and Azure Search document schema unchanged.
        chunks = process_document_chunks(extracted_pages, department, filename, chunk_strategy)
        if not chunks:
            raise HTTPException(status_code=400, detail="Document yielded no indexable chunks.")

        # 4. Preserve Gemini embeddings and the existing 768-dimensional index contract.
        texts_to_embed = [chunk["content"] for chunk in chunks]
        response = gemini_client.models.embed_content(
            model="gemini-embedding-001",
            contents=texts_to_embed,
            config=types.EmbedContentConfig(output_dimensionality=768),
        )
        if not response.embeddings or len(response.embeddings) != len(chunks):
            raise RuntimeError("Embedding provider returned an unexpected number of vectors.")
        for index, embedding in enumerate(response.embeddings):
            chunks[index]["content_vector"] = embedding.values

        # 5. Upsert to the existing Azure AI Search index.
        search_client = SearchClient(
            endpoint=settings.AZURE_SEARCH_ENDPOINT,
            index_name=settings.AZURE_SEARCH_INDEX_NAME,
            credential=AzureKeyCredential(settings.AZURE_SEARCH_ADMIN_KEY)
        )
        search_client.upload_documents(documents=chunks)
        return {
            "status": "success",
            "filename": filename,
            "department": department,
            "chunks_indexed": len(chunks),
            "provider_used": extracted_document.provider_used,
            "fallback_triggered": extracted_document.fallback_triggered,
            "extraction_confidence": extracted_document.confidence,
            "warnings": extracted_document.warnings
        }
    except HTTPException:
        raise
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except Exception as exc:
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
