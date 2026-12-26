# Enterprise Multi-Department RAG Platform

An enterprise document-ingestion and knowledge-retrieval application built with **FastAPI**, **Streamlit**, **Azure Blob Storage**, **Azure Queue Storage**, **Azure AI Search**, **Google Gemini embeddings**, and **Anthropic Claude**. It supports departmental document processing, configurable extraction providers, hybrid retrieval, query routing, and grounded answers with source citations.

## Demo

[Watch the application walkthrough](https://github.com/user-attachments/assets/99aefbd5-e6a2-4d3f-8cf4-77ddd8cbe4af)

## Capabilities

### Document ingestion and extraction
- Supports PDF, DOCX, TXT, PNG, JPG, JPEG, and WEBP uploads.
- Uses native extraction first for digital PDFs, DOCX paragraphs and tables, and UTF-8 text.
- Uses rendered-page OCR for scanned PDFs and image-only content.
- Supports optional Azure AI Document Intelligence `prebuilt-layout` for OCR, layout, and table extraction.
- Supports Gemini, OpenAI Responses API, and Anthropic vision providers as configured fallbacks.
- Extracts embedded raster images from DOCX files and merges their OCR output into the document extraction result.
- Applies image-count, image-size, and pixel-count limits to embedded DOCX media.
- Reports the selected extraction provider, fallback status, heuristic confidence, and warnings.

### Queue-based processing
- Supports synchronous ingestion and optional background processing through Azure Queue Storage.
- Stores pending source files and job-status records in Azure Blob Storage.
- Returns a job ID and exposes a status endpoint for queued, processing, retrying, completed, and failed states.
- Derives a deterministic idempotency key from department, filename, SHA-256 content hash, and chunking strategy; conditional status-blob creation elects one queue dispatcher for repeated identical processing requests.
- Serializes ingestion for each department and filename with a renewable Azure Blob lease, protecting version promotion from concurrent workers.
- Renews queue-message visibility leases while long-running jobs are active.
- Uses bounded retries and terminal job-status retention cleanup.
- Uses at-least-once processing semantics; downstream operations must tolerate retries.

### Document identity, versioning and archival
- Calculates a SHA-256 hash for each uploaded file and uses it to identify a content version within a department and filename.
- Re-indexes identical source bytes to reconcile incomplete Azure AI Search promotion; it does not create a new archive version when the active content is unchanged.
- A changed file with the same department and filename receives a new version-specific chunk identity.
- New chunks are staged as inactive and are excluded from RAG retrieval until the source Blob has been promoted.
- Before replacing the active source Blob, the previous file is copied into the configured archive prefix with its content hash and archival timestamp in Blob metadata.
- Archived blobs are assigned the configured access tier (default: Cool). The active source remains at `{department}/{filename}`.
- After promotion, previous Search chunks are deactivated and removed; retrieval filters to active chunks. Existing legacy chunks with no active flag remain searchable for backward compatibility.
- Identical content uploaded under a different filename is treated as a separate document; content hash is used for version detection within the same department and filename.
- The ingestion form clears after submission and locks its controls while the job is being processed to prevent accidental repeated submissions.

### Retrieval and grounded chat
- Combines BM25 keyword retrieval, 768-dimensional HNSW vector search, departmental OData filtering, and Azure AI Search semantic reranking.
- Routes queries to one or more departments when the selected scope is `All`.
- Produces context-grounded responses with inline references in the format `[Source: filename | Page: X | ChunkID: Y]`.
- Displays retrieved source chunks, department routing, and semantic reranker scores in the Streamlit chat interface.
- Disables chat input while a query is executing and displays a processing indicator.

### API reliability and observability
- Adds or validates an `X-Request-ID` UUID for each request and returns it in the response header.
- Emits structured request-completion logs with request ID, method, path, HTTP status, and duration.
- Returns a safe generic JSON error with the correlation ID for unhandled API exceptions.
- Exposes `/health/live` for process liveness and `/health/ready` for startup readiness.

### Retrieval evaluation
- Provides offline `Recall@K`, `Precision@K`, mean reciprocal rank (MRR), and binary-relevance `nDCG@K` metrics, plus aggregate evaluation across labeled retrieval cases.
- Includes a labeled retrieval fixture and a CLI: `python -m backend.evaluation tests/rag_retrieval_dataset.json --k 3`.
- Keeps evaluation deterministic and independent of paid Azure or model-provider calls; the fixture is a metric smoke test, not a live-service quality measurement.

### Bulk document ingestion
- Supports up to 20 documents per API batch with independent per-file validation, malware scanning, queue jobs, status reporting, and skip/reject messages.
- Enforces a 100 MB per-file limit and a configurable aggregate bulk-request limit (500 MB by default). Files are queued individually so one invalid document does not stop the remaining batch.

### User interface
- Streamlit landing page with backend connectivity check.
- Document-ingestion page with upload validation, queue status polling, progress feedback, and error reporting.
- Enterprise chat page with department scope, conversation history, source evidence, and query execution locking.

## Architecture

### End-to-end platform

```mermaid
flowchart TB
    subgraph UI["Streamlit user interface"]
        HOME["Home and backend check"]
        INGEST_UI["Document ingestion"]
        CHAT_UI["Enterprise chat and source inspector"]
    end

    subgraph API["FastAPI application"]
        INGEST_API["POST /api/ingest"]
        HEALTH["Liveness and readiness probes"]
        STATUS_API["GET /api/ingest/status/{job_id}"]
        CHAT_API["POST /api/chat"]
        EXTRACT["Extraction provider router"]
        CHUNK["Chunking and metadata"]
        EMBED["Gemini embeddings · 768 dimensions"]
        ROUTER["Department and intent classifier"]
        SYNTH["Grounded response generation"]
    end

    subgraph AZURE["Azure data services"]
        BLOB[("Blob Storage\nsource files and job status")]
        QUEUE[("Azure Queue Storage")]
        SEARCH[("Azure AI Search\nBM25 + HNSW + semantic ranker")]
    end

    WORKER["Queue ingestion worker"]
    PROVIDERS["Native parser · Azure Document Intelligence\nGemini vision · OpenAI vision · Anthropic vision"]
    CLAUDE["Anthropic Claude"]

    HOME --> INGEST_UI
    HOME --> CHAT_UI
    INGEST_UI --> INGEST_API
    INGEST_API -->|Queue enabled| BLOB
    INGEST_API -->|Queue enabled| QUEUE
    INGEST_API -->|Synchronous mode| EXTRACT
    QUEUE --> WORKER
    WORKER --> BLOB
    WORKER --> EXTRACT
    EXTRACT --> PROVIDERS
    EXTRACT --> CHUNK
    CHUNK --> EMBED
    EMBED --> SEARCH
    SEARCH -->|Stage new version inactive| PROMOTION["Version promotion"]
    PROMOTION -->|Archive previous source| ARCHIVE[("Blob archive prefix · Cool/Cold/Archive")]
    PROMOTION -->|Replace active source| ACTIVE[("Department active document")]
    PROMOTION -->|Activate new chunks; remove old chunks| SEARCH
    INGEST_API --> STATUS_API
    STATUS_API --> BLOB

    CHAT_UI --> CHAT_API
    CHAT_API --> ROUTER
    ROUTER --> SEARCH
    SEARCH --> SYNTH
    SYNTH --> CLAUDE
    CLAUDE --> CHAT_UI
```

### Asynchronous document-ingestion sequence

```mermaid
sequenceDiagram
    actor User
    participant UI as Streamlit
    participant API as FastAPI
    participant Blob as Blob Storage
    participant Queue as Azure Queue
    participant Worker as Ingestion worker
    participant Extract as Extraction and chunking
    participant Embed as Gemini embeddings
    participant Search as Azure AI Search

    User->>UI: Select file, department and chunk strategy
    UI->>API: POST /api/ingest
    API->>Blob: Save pending source file and queued status
    API->>Queue: Enqueue job
    API-->>UI: 202 Accepted with job_id
    UI->>API: Poll job status
    Worker->>Queue: Receive message and acquire visibility lease
    Worker->>Blob: Read pending source file
    Worker->>Extract: Extract, normalize and chunk
    Extract->>Embed: Generate vectors
    Embed-->>Extract: 768-dimensional vectors
    Extract->>Search: Upsert document chunks
    Worker->>Blob: Update terminal status and remove pending source
    Worker->>Queue: Delete completed message
    API-->>UI: completed / failed status
    UI-->>User: Show result and clear upload form
```

### Document versioning and archival sequence

A document is identified by its department and filename. SHA-256 is used to detect content changes within that identity. A changed upload is indexed as a new version; the old source file is archived before the active Blob is replaced.

```mermaid
sequenceDiagram
    actor User
    participant API as Ingestion API
    participant Blob as Blob Storage
    participant Search as Azure AI Search

    User->>API: Upload document
    API->>Blob: Read active file and calculate SHA-256
    alt Hash is unchanged
        API-->>User: Return unchanged status
    else Hash has changed
        API->>API: Extract content and create chunks
        API->>API: Generate embeddings
        API->>Search: Stage new chunks as inactive
        Search-->>API: Confirm staged chunks
        opt Previous file exists
            API->>Blob: Copy previous file to archive
            API->>Blob: Set archive access tier
        end
        API->>Blob: Replace active file
        API->>Search: Deactivate previous chunks
        API->>Search: Activate new chunks
        API->>Search: Delete obsolete chunks
        API-->>User: Return version and archive details
    end
```

**Promotion and consistency notes**
- New chunks are uploaded with `is_active=false`; chat retrieval filters to `is_active eq true` plus legacy chunks where the field is null.
- The previous Blob is copied to the archive prefix before the active Blob is overwritten. If archive creation or active Blob upload fails, the previous active Blob is not intentionally overwritten.
- Azure AI Search does not provide a transaction spanning all chunk updates. If a Search activation/deactivation operation partially fails after the Blob is promoted, the API reports an error; retry ingestion with the same file to reconcile the Search index.
- This is an archive copy, not a physical move: the old active Blob remains until the replacement upload succeeds.
- Per-document Blob leases serialize concurrent ingestion for the same department and filename. Lease renewal failure stops further promotion steps; the worker can retry the job.
- Azure AI Search updates are not transactional. If a multi-document operation partially fails, re-ingesting the same source re-stages chunks and reconciles active Search records.

### Archive configuration

The following settings are optional; defaults are shown:

```env
DOCUMENT_ARCHIVE_PREFIX=archive
ARCHIVED_BLOB_ACCESS_TIER=Cool
```

The active source is stored at `{department}/{filename}`. Archived versions are stored below `{DOCUMENT_ARCHIVE_PREFIX}/{department}/{filename}/` with a UTC timestamp and the previous content hash in the Blob name. Blob metadata records the hash, archive timestamp, original filename, and department.

Supported tiers are `Hot`, `Cool`, `Cold`, and `Archive`. `Cool` is the default for retained policy versions that may need occasional access. `Archive` is an offline tier: a Blob must be rehydrated before it can be read, so do not use it if an older policy must be retrieved immediately. Tier availability and minimum-retention / early-deletion charges depend on the storage account redundancy and Azure Storage pricing rules; validate these before selecting a tier.

An upload with identical bytes for the same department and filename returns `status=unchanged` after re-indexing and reconciling the Search records; no additional archive version is created. A changed file gets a content-hash-based version identity. The current identity scope is department plus filename; identical files uploaded with different names are not deduplicated.

### Query and retrieval sequence

```mermaid
sequenceDiagram
    actor User
    participant UI as Streamlit chat
    participant API as FastAPI
    participant Claude as Claude classifier
    participant Search as Azure AI Search
    participant LLM as Claude answer generation

    User->>UI: Submit question and department scope
    UI->>UI: Lock chat input and show spinner
    UI->>API: POST /api/chat
    API->>Claude: Classify intent and target departments
    Claude-->>API: Department routing
    API->>Search: Hybrid keyword and vector query
    Search-->>API: Top-K semantically reranked chunks
    API->>LLM: Question plus retrieved evidence
    LLM-->>API: Grounded answer with chunk citations
    API-->>UI: Answer, classification and source chunks
    UI->>UI: Restore chat input and render evidence
```

## Technology stack

| Area | Technology | Responsibility |
|---|---|---|
| API | Python, FastAPI, Uvicorn | Ingestion, status, and chat endpoints |
| UI | Streamlit | Upload, job progress, chat, and source inspection |
| Object storage | Azure Blob Storage | Source files, pending files, and job status |
| Queue | Azure Queue Storage | Background ingestion dispatch |
| Worker | Python worker process | Queue consumption, lease renewal, retry, cleanup |
| Search | Azure AI Search | BM25, HNSW vector search, filters, semantic reranking |
| Embeddings | Google Gemini `gemini-embedding-001` | 768-dimensional document and query vectors |
| Reasoning | Anthropic Claude | Department classification and grounded response generation |
| Optional extraction | Azure AI Document Intelligence | Layout, OCR, and table extraction |
| Optional vision | OpenAI Responses API | Vision-based extraction fallback |
| Infrastructure | ARM JSON, Terraform | Exported Azure resource definitions |

## Repository structure

```text
azure-multidept-rag/
├── .github/
│   └── workflows/
│       └── ci.yml
├── assets/
│   ├── AzureAISearch.png
│   └── DocumentsInBlobStorageforAI.png
├── backend/
│   ├── ingestion/
│   │   ├── document_lock.py
│   │   ├── providers/
│   │   ├── adapter.py
│   │   ├── lease.py
│   │   ├── preprocessing.py
│   │   ├── queueing.py
│   │   ├── router.py
│   │   ├── service.py
│   │   └── worker.py
│   ├── evaluation.py
│   ├── observability.py
│   ├── azure_search.py
│   ├── chunking.py
│   ├── config.py
│   ├── main.py
│   └── rag_engine.py
├── frontend/
│   ├── pages/
│   │   ├── 1_Document_Ingestion.py
│   │   └── 2_Enterprise_Chat.py
│   └── app.py
├── infra/
│   ├── arm/
│   │   └── template.json
│   └── terraform/
│       ├── provider.tf
│       ├── terraform.tf
│       ├── .terraform.lock.hcl
│       ├── aztfexportResourceMapping.json
│       └── aztfexportSkippedResources.txt
├── tests/
├── .env.example
├── config.yaml
├── Dockerfile
├── docker-compose.yml
└── requirements.txt
```

## Local setup

### Prerequisites

- Python 3.11 or later.
- Azure Storage Account with a private Blob container named `documents`.
- Azure AI Search service with semantic ranking enabled.
- Google Gemini API key.
- Anthropic API key.
- Azure Queue Storage when background ingestion is enabled.
- Azure AI Document Intelligence and OpenAI credentials are optional.

### Configure the application

Clone the repository and create a virtual environment:

```bash
git clone https://github.com/swapchavan86/azure-multidept-rag.git
cd azure-multidept-rag
python -m venv .venv
```

Activate the environment.

Windows PowerShell:

```powershell
.\.venv\Scripts\Activate.ps1
```

macOS / Linux:

```bash
source .venv/bin/activate
```

Install dependencies:

```bash
python -m pip install -r requirements.txt
```

Copy `.env.example` to `.env` and configure the Azure Storage, Azure AI Search, Gemini, and Anthropic settings. Configure optional Azure Document Intelligence and OpenAI settings only when those providers are required. Never commit `.env`, credentials, connection strings, API keys, or Terraform state files.

### Run the backend

```bash
uvicorn backend.main:app --reload --port 8000
```

API documentation: [http://127.0.0.1:8000/docs](http://127.0.0.1:8000/docs)

### Run the Streamlit frontend

In a second terminal with the virtual environment activated:

```bash
streamlit run frontend/app.py --server.port 8501
```

Open [http://localhost:8501](http://localhost:8501). If the API is hosted elsewhere, set `RAG_API_URL` to the backend base URL.

## Queue configuration

Synchronous ingestion is the default. To enable Azure Queue Storage background processing, configure the following in `.env`:

```env
INGESTION_QUEUE_ENABLED=true
AZURE_INGESTION_QUEUE_NAME=document-ingestion
INGESTION_QUEUE_MAX_DEQUEUE_COUNT=3
INGESTION_QUEUE_VISIBILITY_TIMEOUT_SECONDS=900
INGESTION_QUEUE_LEASE_RENEW_INTERVAL_SECONDS=300
INGESTION_STATUS_RETENTION_DAYS=7
INGESTION_STATUS_CLEANUP_INTERVAL_SECONDS=86400
```

Start the worker in a separate terminal:

```bash
python -m backend.ingestion.worker
```

Alternatively, start the queue worker with the Docker Compose profile:

```bash
docker compose --profile queue up --build
```

The API creates the queue when queue mode is enabled. The worker renews message visibility while processing. Processing is at-least-once; a job may be retried after a worker interruption or lease loss. The worker retains terminal status records for the configured period and removes pending source blobs after terminal processing.

## Extraction provider configuration

Provider enablement remains in `config.yaml`; all vision model IDs and chat model selection are environment-driven. The extraction pipeline attempts native parsing first and invokes configured OCR or vision providers when required. Provider credentials are configured through environment variables:

```env
AZURE_DOCUMENT_INTELLIGENCE_ENDPOINT=https://<resource-name>.cognitiveservices.azure.com/
AZURE_DOCUMENT_INTELLIGENCE_KEY=<document-intelligence-key>
OPENAI_API_KEY=<openai-api-key>
LLM_PROVIDER=anthropic
LLM_MODEL=claude-haiku-5-5
GEMINI_EMBEDDING_MODEL=gemini-embedding-001
GEMINI_EMBEDDING_DIMENSIONS=768
GEMINI_VISION_MODEL=gemini-3.1-flash-lite
ANTHROPIC_VISION_MODEL=claude-haiku-5-5
OPENAI_VISION_MODEL=gpt-6.1-terra
AZURE_DOCUMENT_INTELLIGENCE_MODEL=prebuilt-layout
```

The extraction adapter preserves the existing chunking and indexing contract. DOCX is represented as one logical page because physical page boundaries are not stable in the parser. Embedded raster images are extracted and sent through the configured vision fallback; unsupported SVG and malformed media are skipped.

## Malware scanning and upload limits

ClamAV scanning is enabled by default and uses the ClamAV TCP INSTREAM protocol. The API fails closed: if the scanner is unavailable, an upload is not queued or indexed. Run a ClamAV daemon reachable by the API and worker processes on the configured host and port. Configure ClamAV `StreamMaxLength` above the 100 MB per-file limit (for example, 110M) and set `MaxFileSize`/`MaxScanSize` high enough for the selected upload policy; otherwise large-file scans are rejected by the scanner.

```env
MALWARE_SCAN_ENABLED=true
MALWARE_SCAN_HOST=127.0.0.1
MALWARE_SCAN_PORT=3310
MALWARE_SCAN_TIMEOUT_SECONDS=10
MAX_INGESTION_FILE_BYTES=104857600
```

The default per-file limit is 100 MB. Bulk ingestion accepts up to 20 files and 500 MB total by default. Each file has its own validation and queue status; invalid/corrupted files are marked `skipped`, malware detections are `rejected`, and the remaining valid files continue processing. Configure `MAX_BULK_FILES` and `MAX_BULK_UPLOAD_BYTES` to change the batch limits.

Queue dispatch uses a Blob-backed pending outbox, bounded send retries, periodic recovery, a dead-letter queue, and per-job/per-document Blob leases. Embeddings and Search indexing are sent in bounded batches. Azure Queue remains at-least-once; this design does not claim transport-level exactly-once delivery.

The API rate limiter applies separate per-client limits to ingestion and chat. It is process-local; deployments with multiple API replicas should enforce shared rate limiting at an API gateway or with a shared Redis-backed limiter.

## Chat and embedding model selection

Chat model selection is controlled by environment variables; changing providers or model IDs does not require source-code changes:

```env
LLM_PROVIDER=anthropic
LLM_MODEL=claude-haiku-5-5
```

For Claude, keep `LLM_PROVIDER=anthropic` and set `LLM_MODEL` to the Haiku, Sonnet, or Opus model ID enabled for the Anthropic account. For Gemini or OpenAI chat, set `LLM_PROVIDER=gemini` or `openai`, set `LLM_MODEL`, and configure the matching API key. Restart the API process after changing settings.

The embedding model is currently Gemini and is configurable independently:

```env
GEMINI_EMBEDDING_MODEL=gemini-embedding-001
GEMINI_EMBEDDING_DIMENSIONS=768
```

Ingestion and query-time embeddings use the same settings. Changing the embedding model or vector dimensions requires recreating/updating the Search vector field and re-indexing all documents; do not mix vectors from different embedding spaces.

## Microsoft Entra ID authentication and department access

The application supports Microsoft Entra delegated authentication through separate API and Streamlit app registrations. FastAPI validates the JWT signature, issuer, audience, expiry and `access_as_user` scope. Entra app roles drive both the Streamlit navigation and server-side authorization:

- `rag.admin`: upload and search across all departments.
- `rag.department.it`, `rag.department.health`, `rag.department.hr`, `rag.department.finance`: upload, chat and catalogue access restricted to the assigned department.
- `rag.employee`: chat-only access; every query searches all configured departments. Upload and Knowledge Base navigation are not available.

Department authorization is enforced in the API and search scope, not only in the UI. The Streamlit frontend uses MSAL authorization-code flow with PKCE and a public client; no client secret is required.

Both provisioning paths are included:
- Terraform creates the Entra API/client registrations, delegated scope, app roles and optional user/group assignments.
- ARM has an opt-in Azure CLI deployment script for the same registrations and role assignments. It requires a pre-authorized user-assigned managed identity with Microsoft Graph permissions.

See [Microsoft Entra ID setup](docs/ENTRA_ID_SETUP.md) for role assignment, provisioning commands, environment settings and E2E validation steps. Entra deployment is optional; local token-based demo authentication remains available with `AUTH_MODE=local`.

## Knowledge Base catalogue

The Streamlit navigation includes a separate **Knowledge Base** page. It lists distinct active indexed documents with filename, department, Blob last-modified/upload timestamp, file size, chunk count, version, and status. The authenticated `GET /api/documents` endpoint enforces department-level read access. The frontend uses `RAG_API_TOKEN`, which must match the backend's `LOCAL_DEMO_TOKEN` when local demo authentication is enabled.

## Portfolio E2E resource cleanup

Use `infra/scripts/run-e2e-and-cleanup.ps1` only with a dedicated test resource group named `rg-rag-e2e-<suffix>` and tagged `portfolio-project=azure-multidept-rag` and `portfolio-test=true`. The script requires an explicit test command. Add `-DeleteResourceGroup` to delete the verified group in a `finally` block even when the test command fails. Use `-DryRun` first. Deletion is irreversible; never apply the marker tags to a shared resource group. See `docs/E2E_RESOURCE_LIFECYCLE.md`.

## Azure infrastructure exports

The `infra/arm/template.json` file contains the exported ARM template. The `infra/terraform/` directory contains the exported Terraform provider and resource configuration, lock file, resource mapping, and skipped-resource report.

These files are **exports of the development environment for documentation and infrastructure reference**. They should be reviewed and parameterized before reuse in another subscription or environment. The export report identifies Storage Blob Service and File Service child resources that were skipped by the export. The templates are not a complete deployment guarantee and do not include Terraform state. Do not commit state files, plan files, environment files, or credentials.

## Validation

Run Python compilation and automated tests:

```bash
python -m compileall -q backend tests
python -m pytest --cov=backend --cov-report=term-missing -q
```

GitHub Actions runs dependency installation, Python compilation, Ruff checks for critical error classes, Bandit security analysis, and pytest with a coverage report on feature branch pushes and pull requests targeting `main`. Cloud integration tests require configured Azure and model-provider resources; the CI suite does not claim live cloud validation.

## Known limitations

- Extraction confidence values are deterministic heuristics, not calibrated probabilities.
- DOCX page numbering is represented as one logical page.
- SVG and malformed or unsupported embedded media are skipped.
- Queue delivery is at-least-once rather than exactly-once. Deterministic enqueue idempotency, the Blob-backed outbox, bounded retries, dead-letter handling, and per-document Blob leases reduce duplicate dispatch and concurrent processing, but do not turn Azure Queue Storage into an exactly-once transport.
- The embedding provider is currently Gemini; the embedding model ID and vector dimensions are configurable, but switching embedding provider is not implemented. Any embedding model/dimension change requires a full knowledge-base re-index.
- The exported Azure templates omit the Storage child resources listed in `infra/terraform/aztfexportSkippedResources.txt`.
- Re-ingestion replacement is keyed by department and filename; identical content uploaded under different filenames remains a separate document.
