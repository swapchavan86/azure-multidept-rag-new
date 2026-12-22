import time
import streamlit as st
import requests

st.set_page_config(page_title="Document Ingestion", page_icon="📄", layout="wide")
st.title("📄 Multi-Department Document Ingestion")

API_URL = "http://127.0.0.1:8000/api/ingest"


def show_ingestion_result(result):
    st.success(f"Successfully ingested **{result['filename']}** into **{result['department']}** ({result['chunks_indexed']} chunks indexed).")
    st.caption(
        f"Extraction provider: {result.get('provider_used', 'unknown')} | "
        f"Fallback: {result.get('fallback_triggered', False)} | "
        f"Confidence heuristic: {result.get('extraction_confidence', 0):.2f}"
    )
    for warning in result.get("warnings", []):
        st.warning(warning)


with st.form("ingest_form"):
    department = st.selectbox("Select Department", ["IT", "Health", "HR", "Finance"])
    chunk_strategy = st.selectbox(
        "Select Chunking Strategy",
        ["recursive", "fixed", "heading"],
        format_func=lambda x: {
            "recursive": "Recursive Paragraph (Recommended)",
            "fixed": "Fixed Size (500 chars, 50 overlap)",
            "heading": "Heading / Section-Based"
        }[x]
    )
    uploaded_file = st.file_uploader(
        "Upload Policy Document (PDF, DOCX, TXT, PNG, JPG, JPEG, WEBP)",
        type=["pdf", "docx", "txt", "png", "jpg", "jpeg", "webp"]
    )
    submitted = st.form_submit_button("Ingest Document")

if submitted:
    if not uploaded_file:
        st.warning("Please select a file before ingesting.")
    else:
        files = {"file": (uploaded_file.name, uploaded_file.getvalue(), uploaded_file.type)}
        data = {"department": department, "chunk_strategy": chunk_strategy}
        try:
            resp = requests.post(API_URL, files=files, data=data, timeout=300)
            if resp.status_code == 200:
                show_ingestion_result(resp.json())
            elif resp.status_code == 202:
                job = resp.json()
                job_id = job["job_id"]
                status_url = f"{API_URL}/status/{job_id}"
                progress = st.progress(0, text=f"Queued ingestion job {job_id}")
                latest = None
                for attempt in range(200):
                    time.sleep(3)
                    status_response = requests.get(status_url, timeout=15)
                    status_response.raise_for_status()
                    latest = status_response.json()
                    state = latest.get("status")
                    progress.progress(min((attempt + 1) / 200, 1.0), text=f"Ingestion job: {state}")
                    if state == "completed":
                        progress.empty()
                        show_ingestion_result(latest["result"])
                        break
                    if state == "failed":
                        progress.empty()
                        st.error(f"Ingestion failed after retries. Job ID: {job_id}; error: {latest.get('error', 'unknown')}")
                        break
                else:
                    st.info(f"Job is still running. Job ID: {job_id}. Check {status_url} for status.")
            else:
                st.error(f"Ingestion failed: {resp.text}")
        except requests.Timeout:
            st.error("Ingestion request timed out. Check backend logs and Azure provider status before retrying.")
        except requests.RequestException as exc:
            st.error(f"Connection error: {exc}")
