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
    uploaded_file = st.file_uploader("Upload Policy Document (PDF, DOCX, TXT)", type=["pdf", "docx", "txt"])
    submitted = st.form_submit_button("Ingest Document")

if submitted:
    if not uploaded_file:
        st.warning("Please select a file before ingesting.")
    else:
        with st.spinner("Uploading to Azure Blob, generating Gemini embeddings, and indexing in Azure AI Search..."):
            files = {"file": (uploaded_file.name, uploaded_file.getvalue(), uploaded_file.type)}
            data = {"department": department, "chunk_strategy": chunk_strategy}
            try:
                resp = requests.post(API_URL, files=files, data=data, timeout=120)
                if resp.status_code == 200:
                    res = resp.json()
                    st.success(f"Successfully ingested **{res['filename']}** into **{res['department']}** ({res['chunks_indexed']} chunks indexed).")
                else:
                    st.error(f"Ingestion failed: {resp.text}")
            except Exception as e:
                st.error(f"Connection error: {e}")