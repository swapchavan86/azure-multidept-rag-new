import os
import time

import requests
import streamlit as st
from frontend.api_client import api_headers
from frontend.auth import require_auth

identity = require_auth()


API_BASE = os.getenv("RAG_API_URL", "http://127.0.0.1:8000").rstrip("/")
API_URL = API_BASE + "/api/ingest"
BULK_API_URL = API_URL + "/bulk"
BULK_STATUS_URL = API_URL + "/status/bulk"
API_HEADERS = api_headers()
DEPARTMENTS = ["IT", "Health", "HR", "Finance"]
if not identity.get("is_admin") and not identity.get("departments"):
    st.error("Your account does not have document-ingestion access.")
    st.stop()
CHUNKING = {
    "recursive": "Recursive paragraph-based (recommended)",
    "fixed": "Fixed size (500 characters, 50 overlap)",
    "heading": "Heading / section-based",
}

if "ingestion_busy" not in st.session_state:
    st.session_state.ingestion_busy = False
if "ingest_form_version" not in st.session_state:
    st.session_state.ingest_form_version = 0


def mark_ingestion_started():
    st.session_state.ingestion_busy = True


st.markdown(
    """
    <style>
    .block-container {max-width: 1250px; padding-top: 2rem; padding-bottom: 2.5rem;}
    [data-testid="stAppViewContainer"] {background: #f6f8fc;}
    [data-testid="stSidebar"] {background: #101b33;}
    [data-testid="stSidebar"] * {color: #eef3ff;}
    .hero {padding:1.45rem 1.7rem;border-radius:18px;color:white;
      background:linear-gradient(120deg,#14284b 0%,#2457a6 58%,#3979c9 100%);
      margin-bottom:1.2rem;box-shadow:0 10px 28px rgba(25,55,100,.14);}
    .hero h1 {font-size:1.85rem;margin:0 0 .35rem 0;color:white;}
    .hero p {margin:0;color:#e0eaff;font-size:.98rem;}
    .section-card {background:white;border:1px solid #e5eaf3;border-radius:16px;
      padding:1.2rem 1.35rem;box-shadow:0 4px 16px rgba(25,45,80,.045);}
    .eyebrow {font-size:.72rem;font-weight:700;letter-spacing:.09em;
      text-transform:uppercase;color:#71809a;}
    </style>
    """,
    unsafe_allow_html=True,
)

st.markdown(
    """
    <div class="hero">
      <div class="eyebrow" style="color:#c6d9ff">Knowledge Base · Content Pipeline</div>
      <h1>Document Ingestion</h1>
      <p>Upload departmental documents, extract their content, and index searchable chunks.</p>
    </div>
    """,
    unsafe_allow_html=True,
)

left, right = st.columns([1.6, 1], gap="large")
with left:
    st.markdown("### Upload a document")
    with st.form(f"ingest_form_{st.session_state.ingest_form_version}", clear_on_submit=False):
        uploaded_files = st.file_uploader(
            "Choose documents",
            type=["pdf", "docx", "txt", "png", "jpg", "jpeg", "webp"],
            accept_multiple_files=True,
            help="Upload up to 20 documents per batch. Supported formats: PDF, DOCX, TXT, PNG, JPG, JPEG and WEBP.",
            disabled=st.session_state.ingestion_busy,
        )
        if identity.get("is_admin"):
            department = st.selectbox(
                "Department", DEPARTMENTS, disabled=st.session_state.ingestion_busy
            )
        else:
            allowed_departments = identity.get("departments", [])
            department = (
                allowed_departments[0] if len(allowed_departments) == 1
                else st.selectbox("Your department", allowed_departments,
                                  disabled=st.session_state.ingestion_busy)
            )
            st.caption(f"Department is enforced by your Microsoft Entra role: {department}.")
        chunk_strategy = st.selectbox(
            "Chunking strategy",
            list(CHUNKING),
            format_func=lambda value: CHUNKING[value],
            disabled=st.session_state.ingestion_busy,
        )
        submitted = st.form_submit_button(
            "Processing..." if st.session_state.ingestion_busy else "Upload and ingest",
            type="primary",
            use_container_width=True,
            disabled=st.session_state.ingestion_busy,
            on_click=mark_ingestion_started,
        )

with right:
    st.markdown("### Processing overview")
    st.markdown(
        """
        <div class="section-card">
          <div class="eyebrow">Pipeline stages</div>
          <p><b>01 · Validate</b><br/>Check file type and upload content.</p>
          <p><b>02 · Queue</b><br/>Persist the source file and enqueue a background job.</p>
          <p><b>03 · Extract and chunk</b><br/>Read text, tables and supported images.</p>
          <p><b>04 · Embed and index</b><br/>Generate vectors and update Azure AI Search.</p>
        </div>
        """,
        unsafe_allow_html=True,
    )
    st.caption("Queue-based processing requires the ingestion worker to be running.")

if submitted:
    if not uploaded_files:
        st.warning("Select at least one document before starting ingestion.")
        st.session_state.ingestion_busy = False
    else:
        files = [
            ("files", (
                uploaded_file.name,
                uploaded_file.getvalue(),
                uploaded_file.type or "application/octet-stream",
            ))
            for uploaded_file in uploaded_files
        ]
        form_data = {"department": department, "chunk_strategy": chunk_strategy}
        try:
            with st.spinner(f"Uploading {len(uploaded_files)} document(s) and starting ingestion..."):
                response = requests.post(
                    BULK_API_URL, files=files, data=form_data, headers=API_HEADERS, timeout=(30, 600)
                )
                response.raise_for_status()
                payload = response.json()
            jobs = payload.get("jobs", [])
            job_statuses = {
                item.get("job_id"): item
                for item in jobs if item.get("job_id")
            }
            if response.status_code == 202 and job_statuses:
                progress = st.progress(0, text="Bulk ingestion queued")
                with st.spinner("Processing bulk documents. Invalid files are skipped individually..."):
                    for _attempt in range(200):
                        pending_ids = [
                            job_id for job_id, item in job_statuses.items()
                            if item.get("status") not in {"completed", "failed", "skipped", "rejected"}
                        ]
                        if not pending_ids:
                            break
                        time.sleep(3)
                        status_response = requests.get(
                            BULK_STATUS_URL,
                            params={"job_ids": ",".join(pending_ids)},
                            headers=API_HEADERS,
                            timeout=30,
                        )
                        status_response.raise_for_status()
                        for latest in status_response.json().get("jobs", []):
                            if latest.get("job_id"):
                                job_statuses[latest["job_id"]] = latest
                        terminal = sum(
                            item.get("status") in {"completed", "failed", "skipped", "rejected"}
                            for item in job_statuses.values()
                        )
                        progress.progress(
                            terminal / max(len(job_statuses), 1),
                            text=f"Completed {terminal} of {len(job_statuses)} queued jobs",
                        )
                jobs = [
                    job_statuses.get(item.get("job_id"), item) if item.get("job_id") else item
                    for item in jobs
                ]
            for item in jobs:
                filename = item.get("filename", "Unnamed file")
                state = item.get("status", "unknown")
                message = item.get("message") or item.get("error")
                if state == "completed":
                    result = item.get("result") or {}
                    st.success(f"{filename}: indexed {result.get('chunks_indexed', 0)} chunks.")
                    if result.get("status") == "unchanged":
                        st.caption("Content is unchanged; no additional version was created.")
                elif state == "skipped":
                    st.warning(f"{filename}: skipped. {message or 'Invalid or corrupted document.'}")
                elif state == "rejected":
                    st.error(f"{filename}: rejected by malware protection. {message or ''}")
                elif state == "failed":
                    st.error(f"{filename}: failed. {message or 'Check backend logs.'}")
                else:
                    st.info(f"{filename}: {state}. Job ID: {item.get('job_id', 'not created')}")
                if item.get("result"):
                    st.json(item["result"])
        except requests.HTTPError as exc:
            detail = exc.response.text[:2000] if exc.response is not None else str(exc)
            request_id = exc.response.headers.get("X-Request-ID") if exc.response is not None else None
            suffix = f" Request ID: {request_id}" if request_id else ""
            st.error(f"Bulk ingestion API error: {detail}{suffix}")
        except requests.Timeout:
            st.error("The bulk request timed out. Check backend and worker status before retrying.")
        except requests.RequestException as exc:
            st.error(f"Cannot connect to the backend at {API_BASE}. Details: {exc}")
        except (ValueError, KeyError) as exc:
            st.error(f"Unexpected bulk API response: {exc}")
        finally:
            st.session_state.ingestion_busy = False
            st.session_state.ingest_form_version += 1
        st.rerun()

st.divider()
st.caption(
    "After submission the file picker resets. The upload controls remain locked "
    "while the ingestion job is running to prevent accidental duplicate submissions."
)
