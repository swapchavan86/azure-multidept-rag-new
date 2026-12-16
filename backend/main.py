from fastapi import FastAPI, UploadFile, File, Form, HTTPException
from azure.storage.blob import BlobServiceClient
from azure.search.documents import SearchClient
from azure.core.credentials import AzureKeyCredential
from google import genai
from google.genai import types
import pypdf
import io
import docx

from backend.config import settings
from backend.chunking import process_document_chunks
from backend.azure_search import create_or_update_index
from pydantic import BaseModel
from backend.rag_engine import classify_query_intent, execute_hybrid_search, generate_grounded_response

app = FastAPI(title="Enterprise Multi-Department RAG Backend")

blob_service = BlobServiceClient.from_connection_string(settings.AZURE_STORAGE_CONNECTION_STRING)
gemini_client = genai.Client(api_key=settings.GEMINI_API_KEY)

@app.on_event("startup")
async def startup_event():
    create_or_update_index()

def extract_pages(file_bytes: bytes, filename: str):
    pages = []
    if filename.lower().endswith(".pdf"):
        reader = pypdf.PdfReader(io.BytesIO(file_bytes))
        for idx, page in enumerate(reader.pages):
            text = page.extract_text() or ""
            pages.append({"page_number": idx + 1, "text": text})
    elif filename.lower().endswith(".docx"):
        doc = docx.Document(io.BytesIO(file_bytes))
        text = "\n".join([p.text for p in doc.paragraphs if p.text])
        pages.append({"page_number": 1, "text": text})
    else:
        pages.append({"page_number": 1, "text": file_bytes.decode("utf-8", errors="ignore")})
    return pages

@app.post("/api/ingest")
async def ingest_document(
    file: UploadFile = File(...),
    department: str = Form(...),
    chunk_strategy: str = Form("recursive")
):
    try:
        content = await file.read()
        
        # 1. Store original binary in Azure Blob Storage
        blob_path = f"{department}/{file.filename}"
        blob_client = blob_service.get_blob_client(container=settings.AZURE_BLOB_CONTAINER_NAME, blob=blob_path)
        blob_client.upload_blob(content, overwrite=True)
        
        # 2. Extract textual structure
        extracted_pages = extract_pages(content, file.filename)
        
        # 3. Apply selected chunking strategy
        chunks = process_document_chunks(extracted_pages, department, file.filename, chunk_strategy)
        if not chunks:
            raise HTTPException(status_code=400, detail="Document yielded no indexable text.")
            
        # 4. Generate batch embeddings using Google Gemini API
        texts_to_embed = [c["content"] for c in chunks]
        response = gemini_client.models.embed_content(
            model="gemini-embedding-001",
            contents=texts_to_embed,
            config=types.EmbedContentConfig(output_dimensionality=768),
        )
        
        for idx, embedding in enumerate(response.embeddings):
            chunks[idx]["content_vector"] = embedding.values
            
        # 5. Upsert to Azure AI Search
        search_client = SearchClient(
            endpoint=settings.AZURE_SEARCH_ENDPOINT,
            index_name=settings.AZURE_SEARCH_INDEX_NAME,
            credential=AzureKeyCredential(settings.AZURE_SEARCH_ADMIN_KEY)
        )
        search_client.upload_documents(documents=chunks)
        
        return {
            "status": "success",
            "filename": file.filename,
            "department": department,
            "chunks_indexed": len(chunks)
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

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