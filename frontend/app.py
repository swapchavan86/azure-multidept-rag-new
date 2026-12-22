import streamlit as st

st.set_page_config(
    page_title="Enterprise Multi-Department RAG",
    page_icon="🏢",
    layout="wide"
)

st.title("🏢 Enterprise Multi-Departmental RAG Platform")
st.markdown("""
Welcome to the Multi-Departmental Knowledge Assistant powered by **Azure AI Search**, **Google Gemini**, and **Anthropic Claude**.

Use the sidebar on the left to navigate:
1. **📄 Document Ingestion**: Upload PDF, DOCX, TXT, PNG, JPG, JPEG, or WEBP files categorized by department with configurable chunking strategies.
2. **💬 Enterprise Chat**: Ask questions across departments with automated ambiguity resolution and verifiable inline citations.
""")