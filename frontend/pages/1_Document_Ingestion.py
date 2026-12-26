import os
import time

import requests
import streamlit as st

st.set_page_config(
    page_title="Document Ingestion",
    page_icon="📄",
    layout="wide",
    initial_sidebar_state="expanded",
)

API_BASE = os.getenv("RAG_API_URL", "http://127.0.0.1:8000").rstrip("/")
API_URL = API_BASE + "/api/ingest"
DEPARTMENTS = ["IT", "Health", "HR", "Finance"]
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
        uploaded_file = st.file_uploader(
            "Choose a document",
            type=["pdf", "docx", "txt", "png", "jpg", "jpeg", "webp"],
            help="Supported formats: PDF, DOCX, TXT, PNG, JPG, JPEG and WEBP.",
            disabled=st.session_state.ingestion_busy,
        )
        department = st.selectbox(
            "Department", DEPARTMENTS, disabled=st.session_state.ingestion_busy
        )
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
    if uploaded_file is None:
        st.warning("Select a document before starting ingestion.")
        st.session_state.ingestion_busy = False
    else:
        files = {
            "file": (
                uploaded_file.name,
                uploaded_file.getvalue(),
                uploaded_file.type or "application/octet-stream",
            )
        }
        form_data = {"department": department, "chunk_strategy": chunk_strategy}

        try:
            with st.spinner(f"Uploading {uploaded_file.name} and starting ingestion..."):
                response = requests.post(
                    API_URL, files=files, data=form_data, timeout=(15, 300)
                )
                response.raise_for_status()
                payload = response.json()

            if response.status_code == 202:
                job_id = payload.get("job_id")
                if not job_id:
                    st.error("The API returned HTTP 202 without a job ID.")
                else:
                    status_url = f"{API_URL}/status/{job_id}"
                    progress = st.progress(0, text="Queued · Waiting for worker")
                    status_message = st.empty()
                    completed = False

                    with st.spinner("Document is being processed. Please wait..."):
                        for attempt in range(200):
                            time.sleep(3)
                            status_response = requests.get(status_url, timeout=20)
                            status_response.raise_for_status()
                            latest = status_response.json()
                            state = latest.get("status", "unknown")
                            progress.progress(
                                min((attempt + 1) / 200, 1.0),
                                text=f"Ingestion status · {state}",
                            )
                            status_message.caption(f"Job ID: {job_id}")

                            if state == "completed":
                                progress.progress(1.0, text="Ingestion completed")
                                result = latest.get("result") or {}
                                st.success(
                                    f"Indexed {result.get('chunks_indexed', 0)} chunks "
                                    f"from {result.get('filename', uploaded_file.name)}."
                                )
                                st.json(result)
                                completed = True
                                break
                            if state in {"failed", "skipped", "rejected"}:
                                message = latest.get("message") or latest.get("error") or "Document was not indexed."
                                if state == "skipped":
                                    st.warning(f"Skipped {uploaded_file.name}: {message}")
                                else:
                                    st.error(f"Rejected/failed {uploaded_file.name}: {message}")
                                completed = True
                                break

                    if not completed:
                        st.warning(
                            f"Job is still running. Job ID: {job_id}. "
                            "Check the backend status endpoint."
                        )
            else:
                result = payload
                st.success(
                    f"Indexed {result.get('chunks_indexed', 0)} chunks "
                    f"from {result.get('filename', uploaded_file.name)}."
                )
                st.json(result)

        except requests.HTTPError as exc:
            detail = exc.response.text[:2000] if exc.response is not None else str(exc)
            request_id = (
                exc.response.headers.get("X-Request-ID")
                if exc.response is not None else None
            )
            suffix = f" Request ID: {request_id}" if request_id else ""
            st.error(f"Ingestion API error: {detail}{suffix}")
        except requests.Timeout:
            st.error("The request timed out. Check backend and worker logs before retrying.")
        except requests.RequestException as exc:
            st.error(f"Cannot connect to the backend at {API_URL}. Details: {exc}")
        except (ValueError, KeyError) as exc:
            st.error(f"Unexpected API response: {exc}")
        finally:
            st.session_state.ingestion_busy = False
            st.session_state.ingest_form_version += 1

        st.rerun()

st.divider()
st.caption(
    "After submission the file picker resets. The upload controls remain locked "
    "while the ingestion job is running to prevent accidental duplicate submissions."
)
