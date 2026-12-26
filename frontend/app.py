import os
import requests
import streamlit as st

st.set_page_config(
    page_title="Enterprise Multi-Department RAG",
    page_icon="🏢",
    layout="wide",
    initial_sidebar_state="expanded",
)

API_BASE = os.getenv("RAG_API_URL", "http://127.0.0.1:8000").rstrip("/")

st.markdown(
    """
    <style>
    .block-container {max-width: 1300px; padding-top: 2.2rem; padding-bottom: 2.5rem;}
    [data-testid="stAppViewContainer"] {background: #f6f8fc;}
    [data-testid="stSidebar"] {background: #101b33;}
    [data-testid="stSidebar"] * {color: #eef3ff;}
    .hero {padding:2rem 2.1rem;border-radius:20px;color:white;background:linear-gradient(120deg,#14284b 0%,#2457a6 58%,#3979c9 100%);box-shadow:0 12px 30px rgba(25,55,100,.14);}
    .hero h1 {font-size:2.1rem;margin:0 0 .5rem 0;color:white;}
    .hero p {color:#e0eaff;margin:0;font-size:1.02rem;}
    .feature {background:white;border:1px solid #e5eaf3;border-radius:16px;padding:1.3rem;height:100%;box-shadow:0 4px 16px rgba(25,45,80,.045);}
    .feature h3 {margin-top:.2rem;}
    .eyebrow {font-size:.72rem;font-weight:700;letter-spacing:.09em;text-transform:uppercase;color:#71809a;}
    </style>
    """,
    unsafe_allow_html=True,
)

st.markdown(
    """
    <div class="hero">
      <div class="eyebrow" style="color:#c6d9ff">Enterprise AI Platform</div>
      <h1>Multi-Department Knowledge Assistant</h1>
      <p>Ingest organizational documents, retrieve relevant evidence, and get grounded answers with traceable sources.</p>
    </div>
    """,
    unsafe_allow_html=True,
)
st.write("")
left, middle, right = st.columns(3, gap="large")
with left:
    st.markdown(
        """
        <div class="feature">
          <div style="font-size:1.8rem">📄</div>
          <div class="eyebrow">Content pipeline</div>
          <h3>Document Ingestion</h3>
          <p>Upload PDF, DOCX, TXT and supported image files. Select a department and chunking strategy before indexing.</p>
        </div>
        """,
        unsafe_allow_html=True,
    )
with middle:
    st.markdown(
        """
        <div class="feature">
          <div style="font-size:1.8rem">💬</div>
          <div class="eyebrow">Knowledge retrieval</div>
          <h3>Enterprise Chat</h3>
          <p>Ask questions across departments, inspect retrieved chunks, and verify answers against source documents.</p>
        </div>
        """,
        unsafe_allow_html=True,
    )

with right:
    st.markdown(
        """
        <div class="feature">
          <div style="font-size:1.8rem">🗂️</div>
          <div class="eyebrow">Indexed content</div>
          <h3>Knowledge Base</h3>
          <p>Browse active indexed documents by department, upload date, file size, and indexing status.</p>
        </div>
        """,
        unsafe_allow_html=True,
    )

st.write("")
st.markdown("### Platform components")
st.caption("Azure AI Search · Azure Blob Storage · Gemini embeddings · Claude response generation")
if st.button("Check backend connection", type="primary"):
    try:
        response = requests.get(API_BASE + "/docs", timeout=10)
        if response.ok:
            st.success(f"Backend is reachable at {API_BASE}.")
        else:
            st.warning(f"Backend responded with HTTP {response.status_code}.")
    except requests.RequestException as exc:
        st.error(f"Backend is not reachable: {exc}")

st.divider()
st.caption("Use the navigation menu in the sidebar to open Document Ingestion or Enterprise Chat.")
