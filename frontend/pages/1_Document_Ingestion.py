import streamlit as st
import requests

st.set_page_config(page_title="Document Ingestion", page_icon="📄", layout="wide")
st.title("📄 Multi-Department Document Ingestion")

API_URL = "http://127.0.0.1:8000/api/ingest"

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
        with st.spinner("Extracting document content, generating embeddings, and indexing in Azure AI Search..."):
            files = {"file": (uploaded_file.name, uploaded_file.getvalue(), uploaded_file.type)}
            data = {"department": department, "chunk_strategy": chunk_strategy}
            try:
                resp = requests.post(API_URL, files=files, data=data, timeout=300)
                if resp.status_code == 200:
                    res = resp.json()
                    st.success(f"Successfully ingested **{res['filename']}** into **{res['department']}** ({res['chunks_indexed']} chunks indexed).")
                    st.caption(
                        f"Extraction provider: {res.get('provider_used', 'unknown')} | "
                        f"Fallback: {res.get('fallback_triggered', False)} | "
                        f"Confidence heuristic: {res.get('extraction_confidence', 0):.2f}"
                    )
                    for warning in res.get("warnings", []):
                        st.warning(warning)
                else:
                    st.error(f"Ingestion failed: {resp.text}")
            except requests.Timeout:
                st.error("Ingestion timed out. Check backend logs and Azure provider status before retrying.")
            except requests.RequestException as exc:
                st.error(f"Connection error: {exc}")
