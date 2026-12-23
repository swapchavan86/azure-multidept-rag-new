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

st.markdown(
    """
    <style>
    .block-container {max-width: 1250px; padding-top: 2rem; padding-bottom: 2.5rem;}
    [data-testid="stAppViewContainer"] {background: #f6f8fc;}
    [data-testid="stSidebar"] {background: #101b33;}
    [data-testid="stSidebar"] * {color: #eef3ff;}
    .hero {
        padding: 1.45rem 1.7rem; border-radius: 18px; color: white;
        background: linear-gradient(120deg, #14284b 0%, #2457a6 58%, #3979c9 100%);
        margin-bottom: 1.2rem; box-shadow: 0 10px 28px rgba(25,55,100,.14);
    }
    .hero h1 {font-size: 1.85rem; margin: 0 0 .35rem 0; color: white;}
    .hero p {margin: 0; color: #e0eaff; font-size: .98rem;}
    .section-card {background:white;border:1px solid #e5eaf3;border-radius:16px;padding:1.2rem 1.35rem;box-shadow:0 4px 16px rgba(25,45,80,.045);}
    .eyebrow {font-size:.72rem;font-weight:700;letter-spacing:.09em;text-transform:uppercase;color:#71809a;}
    </style>
    """,
    unsafe_allow_html=True,
)

st.markdown(
    """
    <div class="hero">
      <div class="eyebrow" style="color:#c6d9ff">Knowledge Base · Content Pipeline</div>
      <h1>Document Ingestion</h1>
      <p>Upload departmental documents, extract their content, and index searchable chunks for the assistant.</p>
    </div>
    """,
    unsafe_allow_html=True,
)

left, right = st.columns([1.6, 1], gap="large")
with left:
    st.markdown("### Upload a document")
    with st.form("ingest_form", clear_on_submit=False):
        uploaded_file = st.file_uploader(
            "Choose a document",
            type=["pdf", "docx", "txt", "png", "jpg", "jpeg", "webp"],
            help="Supported formats: PDF, DOCX, TXT, PNG, JPG, JPEG and WEBP.",
        )
        department = st.selectbox("Department", DEPARTMENTS)
        chunk_strategy = st.selectbox(
            "Chunking strategy",
            list(CHUNKING),
            format_func=lambda value: CHUNKING[value],
        )
        submitted = st.form_submit_button("Upload and ingest", type="primary", use_container_width=True)

with right:
    st.markdown("### Processing overview")
    st.markdown(
        """
        <div class="section-card">
          <div class="eyebrow">Pipeline stages</div>
          <p><b>01 · Validate</b><br/>Check file type and upload content.</p>
          <p><b>02 · Extract</b><br/>Read text, tables and supported images.</p>
          <p><b>03 · Chunk</b><br/>Split content using the selected strategy.</p>
          <p><b>04 · Index</b><br/>Store searchable chunks in Azure AI Search.</p>
        </div>
        """,
        unsafe_allow_html=True,
    )
    st.caption("Queue-based processing requires the ingestion worker to be running.")

if submitted:
    if uploaded_file is None:
        st.warning("Select a document before starting ingestion.")
    else:
        status_area = st.container()
        with status_area:
            st.info(f"Submitting **{uploaded_file.name}** to the {department} department...")
            files = {"file": (uploaded_file.name, uploaded_file.getvalue(), uploaded_file.type or "application/octet-stream")}
            form_data = {"department": department, "chunk_strategy": chunk_strategy}

            try:
                response = requests.post(API_URL, files=files, data=form_data, timeout=(15, 300))
                if response.status_code == 200:
                    result = response.json()
                    st.success(f"Successfully indexed {result.get('chunks_indexed', 0)} chunks from {result.get('filename', uploaded_file.name)}.")
                    st.json(result)
                elif response.status_code == 202:
                    job = response.json()
                    job_id = job.get("job_id")
                    if not job_id:
                        st.error("The API returned HTTP 202 but did not include a job ID.")
                    else:
                        status_url = f"{API_URL}/status/{job_id}"
                        progress = st.progress(0, text=f"Queued · Job {job_id}")
                        status_message = st.empty()
                        latest = None

                        for attempt in range(200):
                            time.sleep(3)
                            status_response = requests.get(status_url, timeout=20)
                            status_response.raise_for_status()
                            latest = status_response.json()
                            state = latest.get("status", "unknown")
                            progress.progress(min((attempt + 1) / 200, 1.0), text=f"Ingestion status · {state}")
                            status_message.caption(f"Job ID: {job_id}")
                            if state == "completed":
                                progress.empty()
                                result = latest.get("result") or {}
                                st.success(f"Successfully indexed {result.get('chunks_indexed', 0)} chunks from {result.get('filename', uploaded_file.name)}.")
                                st.json(result)
                                break
                            if state == "failed":
                                progress.empty()
                                st.error(f"Ingestion failed: {latest.get('error', 'Unknown worker error')}")
                                st.caption(f"Job ID: {job_id}")
                                break
                        else:
                            st.warning(f"Job is still running. Job ID: {job_id}. Check the backend status endpoint.")
                else:
                    st.error(f"Ingestion failed · HTTP {response.status_code}")
                    st.code(response.text[:2000])
            except requests.Timeout:
                st.error("The ingestion request timed out. Check the backend and worker logs before retrying.")
            except requests.RequestException as exc:
                st.error(f"Cannot connect to the backend at {API_URL}. Details: {exc}")
            except (ValueError, KeyError) as exc:
                st.error(f"Unexpected API response: {exc}")

st.divider()
st.caption("Tip: avoid uploading the same document repeatedly unless you intend to create another indexed copy.")
