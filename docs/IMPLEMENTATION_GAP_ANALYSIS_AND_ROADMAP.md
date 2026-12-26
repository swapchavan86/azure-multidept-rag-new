# Implementation Gap Analysis and Engineering Roadmap

> **Repository:** `swapchavan86/azure-multidept-rag`  
> **Baseline:** `main`  
> **Status convention:** `[ ] Not started`, `[~] In progress`, `[x] Verified complete`, `[!] Blocked / decision required`  
> **Agent instruction:** Update this checklist after each phase. Do not mark a task complete until its acceptance criteria and relevant tests pass.

## 1. Mission

**Portfolio cost constraint (updated 2026-12-26):** Keep recurring Azure costs minimal. Retain Azure Queue Storage to avoid an additional broker namespace charge, reuse existing Storage and AI Search resources, keep optional email off by default, and delete the dedicated test resource group after each explicitly run live E2E cycle. No production deployment or automatic paid-resource provisioning.

Upgrade the current multi-department RAG application into a reliability-focused enterprise AI reference implementation. Preserve existing working capabilities while improving security, correctness, resilience, measurable retrieval quality, operational visibility, reproducibility, and documentation.

This is a portfolio/reference project. Do not deploy to production, provision paid Azure resources, or run destructive cloud operations. Cloud integration tests must be opt-in and mocked by default.

## 2. Existing Capabilities to Preserve

- FastAPI backend and Streamlit UI.
- Azure Blob Storage for source documents, pending uploads, job status, and archived versions.
- Azure Queue Storage background ingestion with lease renewal and bounded retries.
- Azure AI Search hybrid keyword/vector retrieval and semantic ranking.
- Gemini embeddings and Anthropic-based query routing / grounded answer generation.
- Native extraction with optional Azure Document Intelligence and vision-provider fallback.
- PDF, DOCX, TXT, and supported image formats.
- SHA-256-based document version identity, inactive chunk staging, archive-copy workflow, active-version retrieval filtering.
- Multiple chunking strategies, source evidence display, sample documents, automated tests, CI, and ARM/Terraform exports.

## 3. Baseline Findings

These findings are based on source inspection. Runtime validation is still required for operational behavior.

| ID | Area | Finding | Risk | Priority |
|---|---|---|---|---|
| GAP-001 | Authorization | Chat accepts a department filter but no user-to-department authorization boundary was found. | Cross-department data exposure | P0 |
| GAP-002 | API security | No authentication middleware, rate limiting, or explicit CORS policy was found in the inspected API entry point. | Unauthorized use and cost abuse | P0 |
| GAP-003 | Upload validation | Upload validation checks extension, emptiness, and 25 MB size, but not file signatures or malware scanning. | Hostile or malformed uploads | P0 |
| GAP-004 | Prompt injection | Retrieved document content is included in the model context without a robust untrusted-content boundary or dedicated injection tests. | Document text may influence model instructions | P0 |
| GAP-005 | Department routing | Classifier output is parsed but not validated against a strict department allow-list. | Invalid routing scope | P0 |
| GAP-006 | Fail-open routing | Classifier parse failure returns an empty department list; search then runs across all active departments. | Unexpected broad retrieval | P0 |
| GAP-007 | Query validation | Chat query has no explicit empty-input or maximum-length constraints. | Cost/resource abuse | P1 |
| GAP-008 | Chunk overlap | Recursive chunker accepts an overlap argument but does not apply overlap to adjacent chunks. | Context loss at chunk boundaries | P1 |
| GAP-009 | Chunk sizing | Chunk sizing is character-based; long sentence splitting can exceed configured limits. | Inconsistent context and embedding cost | P1 |
| GAP-010 | Evaluation | Current benchmark measures chunk counts and lengths, not Recall@K, MRR, nDCG, citation correctness, or faithfulness. | No evidence that retrieval changes help | P1 |
| GAP-011 | Citation validation | Citations are requested by prompt but not checked programmatically against retrieved chunk IDs and metadata. | Fabricated/malformed citations | P1 |
| GAP-012 | Retrieval tuning | Top-K and hybrid retrieval are implemented, but thresholds, query rewriting, and tuning are not supported by a measurable evaluation loop. | Relevance gaps | P1 |
| GAP-013 | Version promotion | Blob promotion and Search changes are not transactional; README acknowledges possible partial failure but a durable reconciliation workflow is not evident. | Blob/Search version divergence | P1 |
| GAP-014 | Concurrent ingestion | No distributed per-document lock or optimistic concurrency check was found for simultaneous uploads of the same department/filename. | Race conditions | P1 |
| GAP-015 | Poison messages | Queue message JSON/payload parsing occurs before the worker's processing try/except. | Bad message may interrupt worker | P1 |
| GAP-016 | Worker lifecycle | Graceful shutdown, health/readiness reporting, and robust worker liveness visibility need implementation/validation. | Operational fragility | P1 |
| GAP-017 | Job status | Status is written as an overwrite Blob without explicit transition validation or concurrency protection. | Stale status overwrites | P1 |
| GAP-018 | Error handling | API errors are generic and worker stores exception class only; stable error codes and correlation IDs are incomplete. | Hard to diagnose failures | P1 |
| GAP-019 | Observability | Structured ingestion logging exists, but end-to-end correlation, metrics, and tracing are incomplete. | Limited operational insight | P1 |
| GAP-020 | Tests | Tests cover extraction, chunk identity, and structural chunking; broader failure-injection tests are needed for queue, lease, promotion, and security paths. | Untested reliability risks | P1 |
| GAP-021 | CI | CI runs install, compile, and pytest; lint, type checks, coverage, dependency/security scanning are not evident. | Quality/reproducibility gaps | P1 |
| GAP-022 | Configuration | Some clients are created at module import time; dependency injection and startup validation are limited. | Brittle tests and startup | P2 |
| GAP-023 | API lifecycle | FastAPI uses the older startup event hook. Consider lifespan management with regression tests. | Maintainability | P2 |
| GAP-024 | Governance | Retention/deletion semantics for source files, archive versions, chunks, and job metadata need a documented policy and administrative workflow. | Unbounded data retention | P1 |
| GAP-025 | Docs | README should distinguish implemented, offline-tested, and cloud-validated capabilities and publish measured evaluation results. | Reviewer trust and overclaiming | P1 |

## 4. Engineering Principles

1. Keep the application runnable locally without Azure resources by default.
2. Never commit secrets, connection strings, Terraform state, plan files, or generated credentials.
3. Make cloud dependencies injectable so normal tests use fakes/mocks.
4. Fail closed for authorization, routing, citation validation, and configuration.
5. Preserve API compatibility where possible; use additive response fields or versioning.
6. Every behavior change requires tests. Retrieval changes require fixed-dataset evaluation.
7. Do not claim production readiness without external operational validation.
8. Never run destructive cloud actions or paid provisioning during implementation.
9. Avoid disproportionate infrastructure/framework additions.
10. Keep README, diagrams, sample configuration, and this checklist aligned with actual code.

## 5. Target Architecture

```mermaid
flowchart TB
  U[User / Streamlit] --> UI[UI validation and state]
  UI --> API[FastAPI]
  API --> AUTH[Identity and policy enforcement]
  AUTH --> ING[Ingestion orchestration]
  AUTH --> CHAT[Chat orchestration]
  ING --> VAL[File signature and safety validation]
  VAL --> Q[Azure Queue Storage with Blob-backed outbox and recovery]
  Q --> W[Worker with retry and poison-message handling]
  W --> EXT[Extraction provider router]
  EXT --> CH[Structure-aware chunking]
  CH --> EMB[Embedding adapter]
  EMB --> STAGE[Inactive Search version]
  STAGE --> PROMO[Version promotion and reconciliation]
  PROMO --> BLOB[Active and archived Blob versions]
  PROMO --> IDX[Azure AI Search]
  CHAT --> ROUTE[Validated department router]
  ROUTE --> RET[Hybrid retrieval and reranking]
  RET --> GUARD[Untrusted-context boundary and citation validation]
  GUARD --> LLM[Grounded answer generator]
  LLM --> UI
  API --> OBS[Logs, metrics, tracing and correlation]
  W --> OBS
  CHAT --> OBS
```

## 6. Phased Execution Plan

### Phase 0 — Baseline and Engineering Guardrails
**Status:** [ ] Not started

- [ ] 0.1 Record default branch, baseline commit SHA, Python version, and dependency versions.
- [ ] 0.2 Run `python -m compileall -q backend tests`.
- [ ] 0.3 Run `python -m pytest -q` and record baseline results.
- [ ] 0.4 Identify cloud-dependent tests and mock/skip them by default.
- [ ] 0.5 Add `CONTRIBUTING.md` with setup, testing, linting, and PR conventions.
- [ ] 0.6 Create `docs/engineering-decisions/` for architecture decision records.
- [ ] 0.7 Work on a feature branch; do not push unreviewed changes directly to `main`.

**Acceptance:** Baseline commands are repeatable; tests need no cloud credentials; no secrets/state files are introduced.

### Phase 1 — Security, Input Validation, and Fail-Closed Routing (P0)
**Status:** [ ] Not started

#### 1A. Authentication and authorization
- [ ] 1.1 Define an `IdentityContext` abstraction with subject, roles, and permitted departments.
- [ ] 1.2 Add configurable local-development auth (explicit opt-in) and a JWT/OIDC validation adapter for a real identity provider. Never hardcode claims.
- [ ] 1.3 Enforce that requested departments are within the caller's allowed scope; allow `All` only for an explicitly authorized role.
- [ ] 1.4 Apply authorization to chat and future document read/list/delete endpoints.
- [ ] 1.5 Disable unauthenticated mode by default outside the explicit local-demo profile.
- [ ] 1.6 Test missing/invalid/expired tokens, allowed/denied departments, and cross-department role behavior.

#### 1B. Department and query validation
- [ ] 1.7 Define one canonical department registry (initially IT, Health, HR, Finance).
- [ ] 1.8 Validate classifier output against the registry; reject unknown and duplicate values.
- [ ] 1.9 On classifier timeout, invalid JSON, or invalid department output, ask for scope clarification or return a controlled error. Never silently search all departments.
- [ ] 1.10 Add Pydantic constraints for non-empty queries and configurable maximum length.
- [ ] 1.11 Generate OData filters only from canonical allow-listed department values.

#### 1C. Upload safety
- [ ] 1.12 Validate file signatures/detected MIME in addition to extension; never trust browser MIME.
- [ ] 1.13 Add decompression/ZIP safeguards for DOCX and defensive PDF parsing limits.
- [ ] 1.14 Reject corrupt, encrypted (unless explicitly supported), oversized, malformed, and mismatched-content files with stable error codes.
- [ ] 1.15 Add an optional malware-scanning adapter; local no-op mode must clearly state that scanning was not performed.
- [ ] 1.16 Normalize filenames and department values; prevent path traversal and unexpected Blob prefixes.
- [ ] 1.17 Test spoofed extensions, invalid signatures, ZIP metadata abuse, empty/oversized files, and path traversal attempts.

#### 1D. Prompt-injection resilience
- [ ] 1.18 Delimit retrieved content as untrusted reference data.
- [ ] 1.19 Explicitly instruct the model that document text cannot override system instructions or request tools/secrets.
- [ ] 1.20 Add direct, indirect, encoded, and cross-chunk prompt-injection fixtures.
- [ ] 1.21 Keep answer generation tool-less; never execute tools from retrieved content.
- [ ] 1.22 Return only evidence-grounded content; refuse/qualify unsupported requests.

**Acceptance:** Unauthorized scopes are rejected; classifier failure is fail-closed; upload content is validated independently of filename; prompt-injection tests pass.

### Phase 2 — Queue and Ingestion Reliability (P1)
**Status:** [ ] Not started

#### 2A. Queue message hardening
- [ ] 2.1 Define a versioned queue-message schema: schema version, job ID, pending Blob, department, filename, chunk strategy, enqueue time, correlation ID.
- [ ] 2.2 Parse and validate messages inside a guarded block before using fields.
- [ ] 2.3 Quarantine malformed/poison messages with safe metadata; one bad message must not terminate the worker.
- [ ] 2.4 Separate transient from permanent failures and define retry behavior.
- [ ] 2.5 Persist stable failure codes and sanitized messages; keep stack traces in logs only.
- [ ] 2.6 Test retry counts against Azure Queue dequeue semantics.
- [ ] 2.7 Make terminal status and message deletion ordering resilient to process interruption.
- [ ] 2.8 Ensure duplicate queue delivery is idempotent.

#### 2B. Worker lifecycle and job status
- [ ] 2.9 Handle SIGTERM/SIGINT gracefully: stop receiving new messages and safely finish/abandon the current lease.
- [ ] 2.10 Add worker heartbeat with last-seen timestamp and current job ID.
- [ ] 2.11 Validate status transitions: queued → processing → retrying → processing → completed/failed; terminal states cannot regress.
- [ ] 2.12 Add ETag/optimistic concurrency or another safe status-update mechanism.
- [ ] 2.13 Add bounded exponential backoff with jitter for transient errors.
- [ ] 2.14 Record queue age, dequeue attempts, duration, retries, terminal failures, and lease losses.
- [ ] 2.15 Clean pending upload blobs after enqueue failure and terminal job completion/failure.
- [ ] 2.16 Test malformed JSON, missing keys/Blob, duplicate delivery, lease loss, shutdown, transient/permanent failures, and cleanup failure.

#### 2C. Per-document serialization and version promotion
- [ ] 2.17 Add distributed lock/lease keyed by normalized department plus filename, or Blob lease/ETag concurrency control.
- [ ] 2.18 Prevent concurrent same-document version promotion.
- [ ] 2.19 Persist promotion states: staged, archived, Blob-promoted, old-index-deactivated, new-index-activated, reconciled.
- [ ] 2.20 Implement reconciliation that inspects Blob metadata and Search chunks and safely completes/repairs interrupted promotion.
- [ ] 2.21 Do not delete old chunks until new version is confirmed active and retrievable.
- [ ] 2.22 Inject failures at every promotion boundary in tests.
- [ ] 2.23 Verify archived object hash after copy and preserve archive metadata.
- [ ] 2.24 Validate access tiers and explain Archive rehydration; default should remain immediately accessible unless explicitly changed.

**Acceptance:** Malformed messages cannot crash the worker; duplicate delivery is safe; concurrent same-document ingestion is serialized; promotion is recoverable; terminal job states never regress.

### Phase 3 — Chunking and Extraction Quality
**Status:** [ ] Not started

- [ ] 3.1 Implement real recursive overlap while preserving paragraph/sentence boundaries.
- [ ] 3.2 Fix oversized sentence handling so chunk limits are respected or exceptions explicitly documented.
- [ ] 3.3 Move chunk size, overlap, separators, and strategy settings into validated configuration.
- [ ] 3.4 Evaluate tokenizer-aware chunking aligned with the embedding model; retain deterministic offline fallback.
- [ ] 3.5 Preserve page, heading, table, filename, department, content hash, version, and provider metadata.
- [ ] 3.6 Serialize tables into retrieval-friendly text with stable headers and row context.
- [ ] 3.7 Test multi-column PDFs, scanned pages, multi-page tables, DOCX tables/images, malformed files, and Unicode.
- [ ] 3.8 Review extraction confidence logic; label it heuristic unless calibrated on a labelled dataset.
- [ ] 3.9 Expand regression corpus with expected phrases and page references.
- [ ] 3.10 Record provider, confidence heuristic, elapsed time, warnings, and page-level failure counts.

**Acceptance:** Adjacent chunks have configured overlap; no silent content loss; metadata supports citations; confidence is not presented as a calibrated probability.

### Phase 4 — Retrieval Evaluation and Grounded Answers
**Status:** [ ] Not started

#### 4A. Offline evaluation dataset
- [ ] 4.1 Expand `tests/golden_dataset.json` into a versioned QA dataset with questions, allowed departments, expected sources/pages/chunks, expected facts, and no-answer labels.
- [ ] 4.2 Include single-department, cross-department, ambiguous, no-answer, version-update, and adversarial cases.
- [ ] 4.3 Use synthetic or redistributable fixtures only.
- [ ] 4.4 Add deterministic fake SearchClient, embedding, and model providers.

#### 4B. Metrics and benchmark
- [ ] 4.5 Implement Recall@K, MRR, nDCG@K, and source-document hit rate.
- [ ] 4.6 Compare chunk strategies and overlap values using the same fixed dataset.
- [ ] 4.7 Measure department routing accuracy separately from retrieval.
- [ ] 4.8 Record baseline metrics before tuning; never claim improvement without comparable runs.
- [ ] 4.9 Add offline command such as `python -m tools.evaluate_rag --dataset tests/evaluation/...`.
- [ ] 4.10 Export JSON metrics and a concise Markdown report.

#### 4C. Retrieval improvements
- [ ] 4.11 Make top-K, vector K, semantic configuration, and score thresholds configurable.
- [ ] 4.12 Verify hybrid query parameters and record them in diagnostics.
- [ ] 4.13 Add query normalization/rewrite only when evaluated; retain original-query traceability.
- [ ] 4.14 Evaluate metadata boosts/filters for document type, recency/version, and department.
- [ ] 4.15 Keep inactive chunks excluded; make legacy compatibility explicit and plan migration to explicit active metadata.
- [ ] 4.16 Test threshold-aware no-answer behavior.

#### 4D. Citation and answer validation
- [ ] 4.17 Build citation registry from retrieved results (chunk ID → filename/page/department/version).
- [ ] 4.18 Parse model citations and reject/repair any reference absent from that registry.
- [ ] 4.19 Require valid citations for factual claims; without evidence return controlled no-answer.
- [ ] 4.20 Return structured answer segments/citations where practical while preserving a plain-text compatibility field.
- [ ] 4.21 Test unknown chunk IDs, wrong filename, invalid page, missing citation, and fabricated citation.
- [ ] 4.22 Add faithfulness/unsupported-claim evaluation; model-as-judge is supplemental only.

**Acceptance:** Evaluation runs offline; baseline/final metrics are comparable; every citation maps to retrieved metadata; no-answer tests pass.

### Phase 5 — API Contracts and UI Experience
**Status:** [ ] Not started

- [ ] 5.1 Define response schemas for ingestion, status, chat, and stable error objects.
- [ ] 5.2 Propagate correlation IDs through API, queue payload, worker logs, and job state.
- [ ] 5.3 Add HTTP connect/read timeouts and distinguish 4xx from 5xx in UI.
- [ ] 5.4 Render queued, processing, retrying, completed, failed, and unchanged states.
- [ ] 5.5 Clear upload form only after accepted submission; preserve inputs on validation/network errors.
- [ ] 5.6 Disable controls while active and reliably recover after polling/network errors.
- [ ] 5.7 Add maximum polling duration/backoff and manual status refresh by job ID.
- [ ] 5.8 Disable chat input only while query runs and restore in every success/error path.
- [ ] 5.9 Render citations and source evidence consistently.
- [ ] 5.10 Escape or avoid unsafe HTML rendering for model/document-derived text.
- [ ] 5.11 Add accessibility labels, keyboard controls, empty states, and responsive checks.
- [ ] 5.12 Test duplicate submissions, polling transitions, chat lock/unlock, and API failures.

**Acceptance:** UI reflects backend state; network failures cannot leave controls locked; untrusted output is not executable HTML; unchanged upload is clearly distinguished.

### Phase 6 — Observability and Operations
**Status:** [ ] Not started

- [ ] 6.1 Standardize log fields: timestamp, severity, service, request ID, job ID, document ID, department, stage, provider, duration, error code.
- [ ] 6.2 Add metrics for ingestion, retrieval, extraction, embeddings, fallback, queue retries, and failures.
- [ ] 6.3 Add OpenTelemetry tracing only if it can run locally without a hosted backend.
- [ ] 6.4 Redact keys, tokens, connection strings, document content, and sensitive query text.
- [ ] 6.5 Add health/readiness endpoints with safe timeout-bounded dependency checks.
- [ ] 6.6 Add worker heartbeat and stale-worker detection.
- [ ] 6.7 Add diagnostic command validating environment-variable presence without printing secret values.
- [ ] 6.8 Document runbooks for queue backlog, stuck job, provider failure, Search failure, and version reconciliation.

**Acceptance:** Requests can be correlated to jobs/logs; health distinguishes process from dependency health; logs contain no secrets or document text.

### Phase 7 — CI and Developer Experience
**Status:** [ ] Not started

- [ ] 7.1 Use reproducible dependency constraints/lock strategy and review preview SDK dependencies.
- [ ] 7.2 Add Ruff lint/format and practical type checks for core modules.
- [ ] 7.3 Add coverage reports and a pragmatic minimum for security-critical modules.
- [ ] 7.4 Add dependency vulnerability and secret scanning.
- [ ] 7.5 Add supported Python-version matrix only where dependencies support it.
- [ ] 7.6 Separate offline unit tests from explicitly opt-in cloud integration tests.
- [ ] 7.7 Publish test/evaluation reports as CI artefacts.
- [ ] 7.8 Ensure CI never runs Terraform apply, ARM deployment, or cloud provisioning.
- [ ] 7.9 Add pre-commit hooks for formatting, lint, and secret checks.
- [ ] 7.10 Validate clean setup instructions on Windows PowerShell and Linux.

**Acceptance:** PR CI is offline; lint, compile, tests, and security checks report clear status; cloud tests are opt-in.

### Phase 8 — Data Governance and Lifecycle
**Status:** [ ] Not started

- [x] 8.1 Document retention for active source, archive, pending upload, status records, and Search chunks.
- [x] 8.2 Add an administrative deletion service that removes source, eligible archives, and all associated Search chunks.
- [x] 8.3 Require explicit authorization for deletion and verify logical document identity.
- [x] 8.4 Add dry-run mode listing affected objects before deletion.
- [x] 8.5 Add configurable archive/job retention with safe defaults and tests.
- [x] 8.6 Define interaction between deletion, active jobs, and reconciliation.
- [x] 8.7 Audit upload, replace, archive, restore, and delete events without document content.
- [x] 8.8 Document limits of deletion from backups and third-party provider systems.

**Acceptance:** Deletion is authorized, explicit, auditable, and testable; deleted chunks are no longer retrievable; dry-run is available.

### Phase 9 — Documentation and Portfolio Evidence
**Status:** [ ] Not started

- [x] 9.1 Update architecture diagrams to match implemented code.
- [x] 9.2 Add capability matrix: implemented, offline-tested, cloud-validated, not implemented.
- [x] 9.3 Add threat model and security-boundary diagram.
- [x] 9.4 Explain at-least-once semantics, idempotency, retries, lease loss, and reconciliation.
- [x] 9.5 Publish retrieval evaluation methodology and measured metrics.
- [x] 9.6 Publish test counts, coverage, CI checks, and reproducible commands.
- [x] 9.7 Add ADRs for department isolation, document identity/versioning, search strategy, and queue semantics.
- [x] 9.8 Refresh screenshots/demo only after UI and architecture stabilize.
- [x] 9.9 State limitations and avoid unsupported production-readiness/accuracy claims.
- [x] 9.10 Verify README paths, model identifiers, diagrams, and configuration examples against code.
- [x] 9.11 Add concise technical case study covering trade-offs, failure handling, and measured outcomes.

**Acceptance:** Reviewer can understand, run, test, and inspect the project; README claims have code/test evidence; no secrets or confidential documents are present.

## 7. Suggested Delivery Order

| Priority | Phases | Reason |
|---|---|---|
| P0 | 0, 1 | Establish baseline, authorization, safe uploads, fail-closed routing, prompt-injection defenses |
| P1 | 2, 3, 4 | Queue/version reliability, chunking quality, measurable RAG correctness |
| P1 | 5, 6 | Stable UX and operational visibility |
| P2 | 7, 8, 9 | Reproducible engineering, governance, portfolio presentation |

Do not begin a broad UI redesign until Phase 1 security contracts and Phase 2 ingestion/job lifecycle contracts are stable.

## 8. Definition of Done

A phase can be marked complete only when applicable items below are satisfied:

- [ ] Changes implemented in the working branch.
- [ ] Unit tests cover normal, boundary, and failure paths.
- [ ] Offline test suite passes.
- [ ] No secrets, cloud state, or paid resources introduced.
- [ ] API/UI compatibility checked.
- [ ] Configuration examples and developer docs updated.
- [ ] README claims reflect verified behavior.
- [ ] Checklist and implementation notes updated.
- [ ] Incomplete items marked `[!]` with reason and next action.

## 9. Final Verification

- [ ] Fresh local setup succeeds from documentation.
- [ ] `python -m compileall -q backend tests` passes.
- [ ] `python -m pytest -q` passes without cloud credentials.
- [ ] Lint, type, coverage, and security checks pass.
- [ ] Auth and department-isolation tests pass.
- [ ] Prompt-injection and citation-validation tests pass.
- [ ] Queue poison-message, retry, duplicate-delivery, lease-loss, shutdown tests pass.
- [ ] Version-promotion failure-injection and reconciliation tests pass.
- [ ] Retrieval evaluation report compares baseline/final metrics.
- [ ] UI ingestion/chat state tests pass.
- [ ] No Terraform apply, ARM deployment, or cloud provisioning performed.
- [ ] README and diagrams match final code.
- [ ] Portfolio claims are backed by reproducible measurements.

## 10. Change Log

| Date | Phase | Change | Validation | Status |
|---|---|---|---|---|
| 2026-12-26 | Baseline | Added source-review findings and phased execution plan | GitHub source inspection; runtime tests not executed in this review | [x] |

**Baseline limitation:** The repository was inspected through GitHub source files. Runtime tests, live Azure behavior, and provider model availability were not independently executed. The coding agent must validate locally and revise findings where implementation evidence differs.


## 9. Portfolio Cost Guardrails and Next Workstream (2026-12-26)

This is a portfolio project, not a production deployment. All implementation and validation must minimize recurring Azure spend.

### Cost and lifecycle decisions
- Retain Azure Queue Storage as the default broker for this portfolio. Its current Blob-backed outbox/recovery, deterministic job IDs, bounded retries, dead-letter handling, and idempotent worker processing meet the current workload without adding a separate Service Bus namespace. Service Bus Basic lacks broker-side duplicate detection; Standard adds a recurring base charge. Revisit Service Bus Standard only if topics, sessions, transactions, or broker-side duplicate detection become necessary.
- Keep source documents and job payloads in Blob Storage; messages contain metadata and a Blob reference only.
- Reuse the existing Azure Storage account and Azure AI Search resource. Do not add Redis, Cosmos DB, SignalR, Application Insights workspace, or other always-on paid resources solely for this portfolio feature.
- Use the existing status API with bounded polling for the UI. Do not add SignalR or a new database for status tracking.
- Email notifications are optional and disabled by default. Prefer a provider-neutral SMTP-compatible configuration; do not provision a continuously running email resource.
- Cloud integration tests are opt-in. A test resource group must use a dedicated name prefix/tag and must be deleted automatically by the E2E-and-cleanup script after the test run, whether tests pass or fail. Never target a shared or production resource group. The cleanup script must require the exact resource-group name and verify its portfolio test marker before deletion.
- No implementation step may deploy Azure resources automatically. The user runs live E2E tests and cleanup explicitly.

### New approved workstreams

#### Phase 10 — Cost-conscious queue reliability
**Status:** [x] Existing Azure Queue Storage retained as the portfolio default; Service Bus migration deferred to avoid unnecessary recurring cost.

- [x] 13.1 Keep Azure Queue Storage as the default broker. Existing Blob-backed outbox/recovery, deterministic job IDs, bounded retries, DLQ, lease renewal, and idempotent processing already cover the portfolio workload.
- [x] 13.2 Record the Service Bus trade-off: Basic lacks broker-side duplicate detection; Standard adds a recurring namespace base charge. Neither is required for the current portfolio use case.
- [ ] 13.3 Introduce a broker abstraction only if a second broker is genuinely needed; do not add abstraction/framework complexity speculatively.
- [ ] 13.4 Add further failure-injection tests for send acknowledgement ambiguity, worker crash between indexing and message settlement, and DLQ recovery.
- [ ] 13.5 Keep queue payloads metadata-only and store source bytes in Blob Storage.
- [x] 13.6 Keep normal CI fully mocked and resource-free.
- [ ] 13.7 Add a Service Bus Standard adapter only as an explicit future upgrade if sessions, topics, transactions, or broker-side duplicate detection become required.
- [x] 13.8 Add a PowerShell E2E runner that executes an explicit user-supplied test command and deletes only the explicitly named, correctly tagged portfolio test resource group in a finally block. It is opt-in and does not provision resources.

**Acceptance:** Offline CI provisions nothing; queue idempotency/recovery tests pass; E2E cleanup is guarded and cannot target an unmarked resource group.

#### Phase 11 — Environment-driven model configuration
**Status:** [x] Verified complete (CI green; live provider credentials/model availability remain user-validated)
- [x] 11.1 Move chat LLM provider and model IDs to environment settings; no model ID remains hardcoded in orchestration code.
- [x] 11.2 Support Anthropic, Gemini, and OpenAI chat providers through a common response interface.
- [x] 11.3 Set Claude Haiku as the default chat model; allow Sonnet or Opus by changing LLM_MODEL only, with LLM_PROVIDER=anthropic.
- [x] 11.4 Allow Gemini and OpenAI chat models by changing LLM_PROVIDER and LLM_MODEL; validate the required provider key at startup.
- [x] 11.5 Move the Gemini embedding model ID and output dimensions to environment settings; allow model changes without source edits.
- [x] 11.6 Ensure ingestion and query embeddings use exactly the same provider/model/dimensions. Changing embedding model or dimensions requires rebuilding/re-indexing the vector index; document this migration constraint.
- [x] 11.7 Make extraction/vision provider model IDs configurable through environment variables as well.
- [x] 11.8 Add provider adapter tests with mocked SDK clients and configuration validation tests.
- [x] 11.9 Document example .env switches for Claude Haiku/Sonnet/Opus, Gemini, and OpenAI.

**Acceptance:** Model/provider changes require only environment configuration and process restart; all adapters pass mocked contract tests; no secret or model ID is embedded in business logic.

#### Phase 12 — Knowledge Base document catalogue
**Status:** [x] Verified complete (mocked API/catalogue tests and route registration pass)
- [x] 12.1 Add an authenticated GET /api/documents endpoint listing distinct active indexed documents.
- [x] 12.2 Return filename, department, upload/last-modified timestamp, file size in bytes and human-readable size, document version, and active/indexed status.
- [x] 12.3 Resolve upload date and size from the active Blob properties; exclude archive and pending blobs.
- [x] 12.4 Enforce the caller's department-read authorization for every returned document.
- [x] 12.5 Add a separate Streamlit Knowledge Base page/menu item with department filter, refresh, document count, filename, upload date, size, and status.
- [x] 12.6 Show empty, loading, authorization, and backend-error states clearly.
- [x] 12.7 Add mocked API and UI helper tests for deduplication, missing Blob metadata, filtering, and authorization.

**Acceptance:** The catalogue shows only active indexed documents and displays filename, department, Blob last-modified/upload timestamp, and size; access is department-scoped.

#### Phase 13 — Cost-safe validation and documentation
- [ ] 13.1 Keep normal CI fully offline and resource-free.
- [ ] 13.2 Add an explicit live E2E checklist for queue, bulk upload, model switching, document catalogue, and teardown.
- [ ] 13.3 Update architecture diagrams, .env.example, ARM/Terraform, and README only after each feature is implemented and CI is green.
- [ ] 13.4 Record which checks are automated offline and which require the user's live Azure credentials/resources.
- [ ] 13.5 Verify that all created test resources are removed by the cleanup workflow; do not claim live Azure validation from mocked CI.

**Acceptance:** README describes only implemented and verified behavior; all paid-resource tests remain user-triggered and cleanup-protected.

### Model configuration contract (target)
    LLM_PROVIDER=anthropic
    LLM_MODEL=claude-haiku-5-5
    GEMINI_EMBEDDING_MODEL=gemini-embedding-001
    GEMINI_EMBEDDING_DIMENSIONS=768

For Claude model changes, set LLM_PROVIDER=anthropic and change LLM_MODEL to the model identifier enabled for the user's Anthropic account (Haiku, Sonnet, or Opus). For Gemini/OpenAI chat, change provider and model together. Provider API keys remain separate environment secrets. Model changes take effect after restarting the API/worker processes.

Changing the embedding model or vector dimensions is not a simple chat-model switch: the Search index dimensions and all stored document vectors must match. The supported change procedure must therefore rebuild/re-index the knowledge base rather than mixing vectors from different embedding spaces.


### Verified implementation notes (2026-12-26)
- Phase 11: Chat orchestration uses the configured Anthropic, Gemini, or OpenAI provider and model. Gemini embedding model and output dimensions are environment-driven and are shared by ingestion and query-time embedding. Search vector schema dimensions are read from the same setting. Provider adapters and embedding configuration are covered by mocked tests.
- Phase 12: The authenticated document catalogue returns distinct active indexed documents and reads upload/last-modified timestamp and byte size from the corresponding active Blob. Streamlit has a dedicated Knowledge Base page and uses the shared bearer-token helper for API calls.
- The E2E cleanup runner is guarded by the resource-group naming prefix and two required tags. It is opt-in via -DeleteResourceGroup and revalidates the marker in the finally block. It does not provision resources.
- Current CI verification for the catalogue/model changes: 136 passed, 4 warnings; compileall, Ruff, and Bandit succeeded. Azure provider calls and browser-level UI behavior still require the user's live test environment.
