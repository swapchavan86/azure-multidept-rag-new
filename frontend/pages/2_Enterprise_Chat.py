import streamlit as st
import requests

st.set_page_config(page_title="Enterprise Chat", page_icon="💬", layout="wide")
st.title("💬 Enterprise Knowledge Assistant")

API_URL = "http://127.0.0.1:8000/api/chat"

if "messages" not in st.session_state:
    st.session_state.messages = []
if "last_sources" not in st.session_state:
    st.session_state.last_sources = []

col_chat, col_inspector = st.columns([2, 1])

with col_chat:
    dept_filter = st.selectbox("Department Scope", ["All", "IT", "Health", "HR", "Finance"])

    for msg in st.session_state.messages:
        with st.chat_message(msg["role"]):
            st.markdown(msg["content"])

    if prompt := st.chat_input("Ask a question (e.g., What should I do if a virus is detected?)"):
        st.session_state.messages.append({"role": "user", "content": prompt})
        with st.chat_message("user"):
            st.markdown(prompt)

        with st.chat_message("assistant"):
            with st.spinner("Analyzing intent and searching enterprise knowledge base..."):
                try:
                    resp = requests.post(
                        API_URL,
                        json={"query": prompt, "department": dept_filter},
                        timeout=60
                    )
                    if resp.status_code == 200:
                        data = resp.json()
                        answer = data.get("answer", "No response returned.")
                        st.session_state.last_sources = data.get("sources", [])
                        st.markdown(answer)
                        st.session_state.messages.append({"role": "assistant", "content": answer})
                    else:
                        st.error(f"API Error: {resp.text}")
                except Exception as e:
                    st.error(f"Backend connection failed: {e}")

with col_inspector:
    st.subheader("🔍 Source Chunk Inspector")
    if not st.session_state.last_sources:
        st.info("Retrieved document chunks and metadata will appear here after you ask a question.")
    else:
        for idx, src in enumerate(st.session_state.last_sources, start=1):
            with st.expander(f"[{idx}] {src.get('source_file')} (Page {src.get('page_number')}) — {src.get('department')}"):
                st.caption(f"Chunk ID: `{src.get('id')}`")
                st.text(src.get("content", ""))