import os
import requests
import streamlit as st
from frontend.api_client import api_headers
from frontend.auth import require_auth

identity = require_auth()

API_BASE = os.getenv("RAG_API_URL", "http://127.0.0.1:8000").rstrip("/")
API_HEADERS = api_headers()
DEPARTMENTS = ["All", "IT", "Health", "HR", "Finance"]
if identity.get("is_employee"):
    st.error("The document catalogue is available to administrators and department members only.")
    st.stop()

st.title("Knowledge Base")
st.caption("Browse documents that are currently available in the active AI search index.")
department_options = DEPARTMENTS if identity.get("is_admin") else identity.get("departments", [])
selected_department = st.selectbox("Department", department_options)
if st.button("Refresh documents", type="primary"):
    st.session_state["kb_refresh"] = True

try:
    with st.spinner("Loading indexed documents..."):
        response = requests.get(
            API_BASE + "/api/documents",
            params={"department": selected_department},
            headers=API_HEADERS,
            timeout=30,
        )
        response.raise_for_status()
        payload = response.json()
    documents = payload.get("documents", [])
    st.metric("Active indexed documents", payload.get("count", len(documents)))
    if not documents:
        st.info("No active indexed documents found for this department.")
    else:
        rows = []
        for item in documents:
            size = item.get("size_bytes")
            if size is None:
                size_label = "Unavailable"
            elif size < 1024:
                size_label = f"{size} B"
            elif size < 1024 * 1024:
                size_label = f"{size / 1024:.1f} KB"
            else:
                size_label = f"{size / (1024 * 1024):.2f} MB"
            rows.append({
                "Document": item.get("filename"),
                "Department": item.get("department"),
                "Uploaded": item.get("uploaded_at") or "Unavailable",
                "Size": size_label,
                "Chunks": item.get("chunk_count", 0),
                "Status": item.get("status", "unknown"),
                "Version": item.get("document_version") or "Unknown",
            })
        st.dataframe(rows, use_container_width=True, hide_index=True)
        missing = sum(item.get("status") == "blob_missing" for item in documents)
        if missing:
            st.warning(f"{missing} indexed document(s) have no matching active Blob. Reconciliation is required.")
except requests.HTTPError as exc:
    status = exc.response.status_code if exc.response is not None else "unknown"
    detail = exc.response.text[:1200] if exc.response is not None else str(exc)
    st.error(f"Knowledge Base API returned HTTP {status}: {detail}")
except requests.RequestException as exc:
    st.error(f"Cannot connect to the backend at {API_BASE}: {exc}")
except ValueError as exc:
    st.error(f"Unexpected Knowledge Base response: {exc}")
