# 🏢 Enterprise Multi-Departmental RAG Platform

A **Retrieval-Augmented Generation (RAG)** platform designed for multi-departmental enterprise knowledge retrieval. Built using **Azure AI Search**, **Azure Blob Storage**, **Google Gemini Embeddings**, and **Anthropic Claude** reasoning engines, the system resolves cross-departmental query ambiguity while enforcing strict grounding with verifiable inline citations.

---

# Demo

https://github.com/user-attachments/assets/fe03bf6e-41a1-40a7-9b7b-a23c79cdc97e

---

## Images
<img src="assets/AzureAISearch.png" alt="AI Search Screen" width="800"/>

<img src="assets/DocumentsInBlobStorageforAI.png" alt="Documents in blob storage" width="800"/>

---
## 🎯 Key Architectural Highlights

* **Multi-Departmental Document Lake:** Organizes source documents (`PDF`, `DOCX`, `TXT`) inside Azure Blob Storage under isolated departmental paths (`documents/{department}/{filename}`).
* **Configurable Chunking Engine:** Supports three distinct document-splitting strategies to evaluate retrieval trade-offs:
  * **Recursive Paragraph Chunking** (Context-preserving paragraph and sentence splits)
  * **Fixed-Size Chunking** (Uniform character windows with configurable overlap)
  * **Heading / Section-Based Chunking** (Structural splitting anchored to document headings)
* **Hybrid & Semantic Retrieval:** Combines HNSW Vector Search (`768-dimensional` cosine similarity), BM25 keyword matching, OData departmental filtering, and Microsoft Semantic Reranking inside Azure AI Search.
* **Cross-Department Ambiguity Resolution:** Intelligently detects ambiguous queries spanning multiple domains (e.g., asking *"What should I do if a virus is detected?"* across **IT Security** and **Health & Safety** policies) and structures responses separately by department.
* **Zero-Hallucination Guardrails & Source Inspector:** Enforces strict context-only generation with inline chunk citations (`[Source: filename | Page: X | ChunkID: Y]`) paired with an interactive Streamlit Source Chunk Inspector.
* **FinOps & Zero-Waste Cost Strategy:** Decouples heavy LLM compute from hourly cloud infrastructure by pairing ephemeral Azure AI Search (Basic Tier) with pay-per-token Gemini and Claude APIs—allowing cloud resources to be created only for development and demo sessions.

---

## 🏗️ System Architecture

```mermaid
flowchart TD
    subgraph Ingestion ["Phase 1: Multi-Department Ingestion"]
        UI_Ingest["Streamlit Ingestion UI"] -->|POST /api/ingest| API_Ingest["FastAPI Backend"]
        API_Ingest -->|Store Raw Binary| Blob[("Azure Blob Storage\ndocuments/{dept}/{file}")]
        API_Ingest -->|Extract & Split| Chunker["Chunking Engine\n(Recursive / Fixed / Heading)"]
        Chunker -->|Batch Text + Metadata| Gemini_Emb["Google Gemini API\n(gemini-embedding-001, 768d)"]
        Gemini_Emb -->|Vectors + Metadata| Search_Idx[("Azure AI Search\nHNSW + Semantic Index")]
    end

    subgraph Retrieval ["Phase 2: Context-Aware Chat & Verification"]
        UI_Chat["Streamlit Chat & Inspector UI"] -->|POST /api/chat| API_Chat["FastAPI Backend"]
        API_Chat -->|1. Intent & Dept Routing| Claude_Router["Anthropic Claude\n(Query Classifier)"]
        Claude_Router -->|2. OData Filter + Query| Search_Idx
        Search_Idx -->|3. Top-K Reranked Chunks| Claude_Synth["Anthropic Claude\n(Grounded Synthesis)"]
        Claude_Synth -->|4. Structured Answer + Citations| UI_Chat
    end
```

---

## 🛠️ Tech Stack

| Layer | Technology | Purpose |
| :--- | :--- | :--- |
| **Backend API** | Python 3.11+, FastAPI, Uvicorn | Asynchronous REST endpoints (`/api/ingest`, `/api/chat`) |
| **Frontend UI** | Streamlit | Multi-page interface for document ingestion, chat, and citation inspection |
| **Document Storage** | Azure Blob Storage (Standard LRS) | Departmental raw file storage (`documents/{department}/{file}`) |
| **Vector & Hybrid Search** | Azure AI Search (Basic Tier) | Unified HNSW vector index, BM25 keyword search, and Semantic Ranker |
| **Embeddings** | Google Gemini API (`gemini-embedding-001`) | 768-dimensional dense text embeddings (`output_dimensionality=768`) |
| **Reasoning & Routing** | Anthropic Claude API | Query intent disambiguation and strictly grounded answer synthesis |
| **Document Parsing** | `pypdf`, `python-docx` | Page-level text extraction with page number tracking |

---

## 📂 Project Structure

```text
azure-multidept-rag/
├── .env.example
├── requirements.txt
├── README.md
├── config.yaml
├── backend/
│   ├── main.py
│   ├── config.py
│   ├── azure_search.py
│   ├── chunking.py
│   ├── rag_engine.py
│   └── ingestion/
└── frontend/
    ├── app.py
    └── pages/
```

---

## 🚀 Local Setup & Execution Guide

### 1. Prerequisites
* Python 3.11 or higher
* An active **Azure Subscription** with:
  * **Azure Storage Account** (with a private container named `documents`)
  * **Azure AI Search** (Basic Tier with Semantic Ranker enabled)
* API Keys for **Google AI Studio (Gemini)** and **Anthropic Console (Claude)**

### 2. Clone & Configure Environment

```bash
git clone https://github.com/<your-username>/azure-multidept-rag.git
cd azure-multidept-rag
python -m venv .venv
```

Windows PowerShell:
```powershell
.\.venv\Scripts\Activate.ps1
```

macOS / Linux:
```bash
source .venv/bin/activate
pip install -r requirements.txt
```

### 3. Configure `.env`

Copy `.env.example` to `.env` and populate Azure, Gemini and Anthropic credentials. Azure Document Intelligence and OpenAI are optional.

### 4. Run Backend & Frontend

Backend:
```bash
uvicorn backend.main:app --reload --port 8000
```

Frontend:
```bash
streamlit run frontend/app.py --server.port 8501
```

API documentation: `http://127.0.0.1:8000/docs`; UI: `http://localhost:8501`.

---

## Multi-Provider Document Extraction

The ingestion API uses a parser abstraction before the existing chunking and indexing pipeline.

- Native extraction first: digital PDF text, DOCX paragraphs and tables, and UTF-8 TXT.
- Scanned PDF and image pages: PyMuPDF rendering followed by the configured vision providers.
- Optional Azure AI Document Intelligence `prebuilt-layout` for OCR and table extraction.
- Gemini, OpenAI Responses API, and Anthropic vision fallback providers.
- Backward-compatible indexing: the existing chunking module, Gemini 768-dimensional embeddings, Azure Blob path convention, and Azure AI Search schema are retained.
- Extraction response includes provider, fallback flag, heuristic confidence, and warnings.

Confidence values are deterministic heuristics, not calibrated probabilities. DOCX page numbering is represented as one logical page because DOCX does not provide stable physical page boundaries in this parser. Embedded raster images in DOCX files are extracted from the package and passed to the configured vision fallback providers; OCR text and detected tables are merged into that single logical page. Extraction is bounded to 20 raster images per DOCX, 5 MB uncompressed per image, and 25 megapixels per image. SVG and malformed/unsupported media are skipped.

### Optional provider configuration

```env
AZURE_DOCUMENT_INTELLIGENCE_ENDPOINT=https://<resource-name>.cognitiveservices.azure.com/
AZURE_DOCUMENT_INTELLIGENCE_KEY=<document-intelligence-key>
OPENAI_API_KEY=<openai-api-key>
```

Provider order is Azure Document Intelligence, Gemini, OpenAI, then Anthropic. Azure Document Intelligence and OpenAI are skipped when their credentials are not configured. Model names and quality threshold are configured in `config.yaml`.

---

## Optional asynchronous ingestion with Azure Queue Storage

Synchronous ingestion remains the default. Enable background processing with:

```env
INGESTION_QUEUE_ENABLED=true
AZURE_INGESTION_QUEUE_NAME=document-ingestion
INGESTION_QUEUE_MAX_DEQUEUE_COUNT=3
INGESTION_QUEUE_VISIBILITY_TIMEOUT_SECONDS=900
INGESTION_QUEUE_LEASE_RENEW_INTERVAL_SECONDS=300
INGESTION_STATUS_RETENTION_DAYS=7
INGESTION_STATUS_CLEANUP_INTERVAL_SECONDS=86400
```

The API stores the uploaded file in the existing Blob container, enqueues a job, and returns HTTP `202` with a `job_id`. Poll `GET /api/ingest/status/{job_id}` for `queued`, `processing`, `retrying`, `completed`, or `failed`.

The worker renews the queue message visibility lease every 300 seconds by default, preventing long-running extraction/embedding jobs from becoming visible to another worker while the current worker still owns them. If lease renewal fails, the worker does not delete or mark the message complete; the message can become visible again and be retried. Processing is therefore at-least-once, not exactly-once. Ensure document chunk IDs and downstream writes remain safe for retries.

Terminal job status blobs (`completed` and `failed`) are removed after the configured retention period. Active or retrying statuses are retained. Cleanup runs at worker startup and then at the configured interval. Pending source blobs are removed after successful completion or terminal failure.

Run the worker separately:

```bash
python -m backend.ingestion.worker
```

Or start the optional Docker Compose worker profile:

```bash
docker compose --profile queue up --build
```

---

## Verification

Run local automated checks:

```bash
python -m compileall -q backend tests
python -m pytest -q
```

GitHub Actions runs dependency installation, Python compilation, and the pytest suite on feature branch pushes and pull requests to `main`.

For live integration testing, use digital PDF, scanned PDF, DOCX with tables, DOCX containing embedded screenshots/charts, TXT, and PNG/JPG/WEBP files. The golden dataset now executes native TXT/DOCX extraction contracts and checks embedded-image discovery; vision-provider tests use mocks. A structural benchmark runs fixed, recursive, and heading chunking across the three sample PDFs and records chunk-count and size distributions without claiming retrieval-quality superiority. Live OCR and Azure tests require configured credentials and services; CI does not validate cloud credentials or network access.
