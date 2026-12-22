# 🏢 Enterprise Multi-Departmental RAG Platform

A production-grade, cost-optimized **Retrieval-Augmented Generation (RAG)** platform designed for multi-departmental enterprise knowledge retrieval. Built using **Azure AI Search**, **Azure Blob Storage**, **Google Gemini Embeddings**, and **Anthropic Claude** reasoning engines, the system resolves cross-departmental query ambiguity while enforcing strict grounding with verifiable inline citations.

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
* **FinOps & Zero-Waste Cost Strategy:** Decouples heavy LLM compute from hourly cloud infrastructure by pairing ephemeral Azure AI Search (Basic Tier) with pay-per-token Gemini and Claude APIs—keeping full development and demo costs under **₹500**.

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
├── .env.example                # Environment variable template (safe for version control)
├── .gitignore                  # Excludes .env, .venv, and cache artifacts
├── requirements.txt            # Python package dependencies
├── README.md                   # Project documentation and setup guide
├── sample_docs/                # Sample multi-department policy documents
│   ├── IT_Security_Virus_Policy.pdf
│   ├── Health_Viral_Outbreak_SOP.pdf
│   └── HR_Remote_Work_Guidelines.pdf
├── backend/
│   ├── __init__.py
│   ├── main.py                 # FastAPI app, startup index creation, /ingest & /chat routes
│   ├── config.py               # Pydantic settings loader
│   ├── azure_search.py         # Azure AI Search schema, HNSW & semantic configuration
│   ├── chunking.py             # Fixed, recursive, and heading chunking strategies
│   └── rag_engine.py           # Intent classification, hybrid search, grounded synthesis
└── frontend/
    ├── app.py                  # Streamlit landing page
    └── pages/
        ├── 1_Document_Ingestion.py   # Multi-department document upload UI
        └── 2_Enterprise_Chat.py      # Chat interface with Source Chunk Inspector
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

# Create and activate virtual environment
python -m venv .venv

# Windows (PowerShell)
.\.venv\Scripts\Activate.ps1

# macOS / Linux
source .venv/bin/activate

# Install dependencies
pip install -r requirements.txt
```

### 3. Configure `.env`
Copy `.env.example` to `.env` and populate your credentials:
```bash
cp .env.example .env
```

```env
AZURE_STORAGE_CONNECTION_STRING=DefaultEndpointsProtocol=https;AccountName=...;AccountKey=...;EndpointSuffix=core.windows.net
AZURE_BLOB_CONTAINER_NAME=documents
AZURE_SEARCH_ENDPOINT=https://<your-search-service>.search.windows.net
AZURE_SEARCH_ADMIN_KEY=<your-primary-admin-key>
AZURE_SEARCH_INDEX_NAME=multidept-rag-index
GEMINI_API_KEY=<your-gemini-api-key>
ANTHROPIC_API_KEY=<your-anthropic-api-key>
```

### 4. Run Backend & Frontend
Open two separate terminals with `.venv` activated:

**Terminal 1 — FastAPI Backend:**
```bash
uvicorn backend.main:app --reload --port 8000
```
*(Interactive API documentation is available at `http://127.0.0.1:8000/docs`)*

**Terminal 2 — Streamlit Frontend:**
```bash
streamlit run frontend/app.py --server.port 8501
```
*(Access the web UI at `http://localhost:8501`)*

---

## 🧪 Verification Scenarios

1. **Multi-Department Ingestion:** Upload `IT_Security_Virus_Policy.pdf` under **IT**, `Health_Viral_Outbreak_SOP.pdf` under **Health**, and `HR_Remote_Work_Guidelines.pdf` under **HR**.
2. **Cross-Department Disambiguation:** Set the chat filter to `All` and ask: *"What should I do if a virus is detected?"* The assistant separates guidance into **IT Department Policy** (malware containment) and **Health & Safety SOP** (medical isolation) with inline citations.
3. **Citation Inspection:** Expand the **Source Chunk Inspector** panel on the right to verify the exact retrieved chunk text, page number, and chunk ID.
4. **Hallucination Guardrail:** Ask an out-of-scope question (e.g., *"What is today's stock price?"*). The system strictly responds: *"I cannot find this information in the uploaded knowledge base."*

---

## 💰 FinOps & Resource Cleanup

Azure AI Search (Basic Tier) is billed hourly. To avoid ongoing charges after testing or demonstrations, delete the resource group (`rg-rag-multidept-dev`) from the Azure Portal immediately upon completion.


---

## Multi-Provider Document Extraction

The ingestion API now uses a parser abstraction before the existing chunking and indexing pipeline:

- **Native extraction first:** digital PDF text, DOCX paragraphs and tables, and UTF-8 TXT use local parsers.
- **Scanned PDF and images:** PDF pages with little or no extractable text are rendered to PNG using PyMuPDF. PNG, JPG, JPEG, and WEBP uploads are supported.
- **Vision fallback:** Gemini is tried first, followed by Anthropic when configured. Provider model names and the confidence threshold are in the root `config.yaml`.
- **Backward-compatible indexing:** extracted pages are adapted to the existing `page_number` / `text` contract. The existing chunking module, Gemini 768-dimensional embeddings, Azure Blob path convention, and Azure AI Search schema are retained.
- **Ingestion response:** includes the provider used, whether fallback ran, a heuristic confidence score, and extraction warnings.

The current confidence values are **heuristics**, not calibrated probabilities. Validate extraction quality against representative digital PDFs, scanned PDFs, DOCX files with tables, and image samples before production use. The initial upload limit is 25 MB. DOCX page numbering is represented as one logical page because DOCX does not provide stable physical page boundaries in this parser.

### New dependencies and tests

Install the updated requirements with `pip install -r requirements.txt`. Run local checks with:

```bash
python -m compileall -q backend tests
pytest -q
```

GitHub Actions runs the same checks on pushes to feature branches and pull requests to main.


### Optional Azure AI Document Intelligence provider

For scanned PDFs, images, and layout-heavy documents, the parser factory can use Azure AI Document Intelligence `prebuilt-layout` before Gemini and Anthropic. It maps page lines and table cells into the same structured extraction contract. The SDK call uses `DocumentIntelligenceClient.begin_analyze_document("prebuilt-layout", body=...)`. OpenAI vision uses the Responses API and defaults to `gpt-6.1-terra`.

Configure these optional values in `.env` to enable it:

```env
AZURE_DOCUMENT_INTELLIGENCE_ENDPOINT=https://<resource-name>.cognitiveservices.azure.com/
AZURE_DOCUMENT_INTELLIGENCE_KEY=<document-intelligence-key>
OPENAI_API_KEY=<openai-api-key>
```

If the Azure endpoint or key is absent, that provider is skipped. OpenAI is also optional and is skipped unless `OPENAI_API_KEY` is set. The configured provider order is Azure Document Intelligence, Gemini, OpenAI, then Anthropic. See the [official Azure Python SDK layout sample](https://github.com/Azure/azure-sdk-for-python/blob/main/sdk/documentintelligence/azure-ai-documentintelligence/samples/sample_analyze_layout.py).

Extraction confidence is now calculated from text readability, content completeness, and table shape. It is a deterministic quality heuristic, not a calibrated probability. The fallback router compares extraction quality per page and retains the best page result, so a vision provider does not replace a stronger native-text page.


### Optional asynchronous ingestion with Azure Queue Storage

Synchronous ingestion remains the default. To enable background processing, configure:

```env
INGESTION_QUEUE_ENABLED=true
AZURE_INGESTION_QUEUE_NAME=document-ingestion
INGESTION_QUEUE_MAX_DEQUEUE_COUNT=3
```

The API stores the uploaded file in the existing Blob container, enqueues a job, and returns HTTP `202` with a `job_id`. Poll `GET /api/ingest/status/{job_id}` for `queued`, `processing`, `retrying`, `completed`, or `failed` status. Job status is persisted as JSON blobs under `ingestion-status/`; pending source files are stored under `ingestion-pending/` and removed after completion or terminal failure.

Run the worker in a separate process:

```bash
python -m backend.ingestion.worker
```

With Docker Compose, start the optional worker profile:

```bash
docker compose --profile queue up --build
```

The worker retries a job up to the configured dequeue limit. Keep the API and worker on the same `.env` configuration. For local synchronous testing, leave `INGESTION_QUEUE_ENABLED=false`.
