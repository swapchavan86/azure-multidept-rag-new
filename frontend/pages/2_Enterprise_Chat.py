import os
import requests
import streamlit as st
from frontend.api_client import api_headers
from frontend.auth import require_auth

identity = require_auth()


API_URL = os.getenv("RAG_API_URL", "http://127.0.0.1:8000").rstrip("/") + "/api/chat"
DEPARTMENTS = ["All", "IT", "Health", "HR", "Finance"]
API_HEADERS = api_headers()

st.markdown(
    """
    <style>
    .block-container {max-width: 1500px; padding-top: 2rem; padding-bottom: 2.5rem;}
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
    .section-card {
        background: white; border: 1px solid #e5eaf3; border-radius: 16px;
        padding: 1rem 1.1rem; box-shadow: 0 4px 16px rgba(25,45,80,.045);
    }
    .eyebrow {font-size: .72rem; font-weight: 700; letter-spacing: .09em;
        text-transform: uppercase; color: #71809a;}
    .small-muted {color: #71809a; font-size: .88rem;}
    div[data-testid="stChatMessage"] {
        background: white; border: 1px solid #e8edf5; border-radius: 14px;
        padding: .8rem 1rem; margin-bottom: .8rem;
        box-shadow: 0 3px 12px rgba(25,45,80,.035);
    }
    div[data-testid="stChatInput"] {border-color: #d8e1ef;}
    div[data-testid="stExpander"] {border: 1px solid #e5eaf3; border-radius: 12px; background: white;}
    .stButton button {border-radius: 10px; font-weight: 600;}
    </style>
    """,
    unsafe_allow_html=True,
)

if "messages" not in st.session_state:
    st.session_state.messages = []
if "last_sources" not in st.session_state:
    st.session_state.last_sources = []
if "last_classification" not in st.session_state:
    st.session_state.last_classification = None
if "last_error" not in st.session_state:
    st.session_state.last_error = None
if "chat_busy" not in st.session_state:
    st.session_state.chat_busy = False
if "pending_query" not in st.session_state:
    st.session_state.pending_query = None


def queue_chat_query():
    st.session_state.pending_query = st.session_state.chat_prompt
    st.session_state.chat_busy = True

st.markdown(
    """
    <div class="hero">
      <div class="eyebrow" style="color:#c6d9ff">Enterprise AI · Knowledge Retrieval</div>
      <h1>Knowledge Assistant</h1>
      <p>Ask questions across business departments and inspect the source evidence behind every answer.</p>
    </div>
    """,
    unsafe_allow_html=True,
)

top_left, top_right = st.columns([5, 1])
with top_left:
    st.caption("Select a department scope, then ask a question about the documents indexed in your knowledge base.")
with top_right:
    if st.button("Clear chat", use_container_width=True):
        st.session_state.messages = []
        st.session_state.last_sources = []
        st.session_state.last_classification = None
        st.session_state.last_error = None
        st.rerun()

chat_col, source_col = st.columns([1.85, 1], gap="large")

with chat_col:
    st.markdown('<div class="section-card">', unsafe_allow_html=True)
    if identity.get("is_admin"):
        dept_filter = st.selectbox(
            "Department scope", DEPARTMENTS, key="chat_department",
            help="Administrators can search any department.",
        )
    elif identity.get("is_employee"):
        dept_filter = "All"
        st.caption("Employee access: search across all configured departments.")
    else:
        allowed_departments = identity.get("departments", [])
        dept_filter = (
            allowed_departments[0] if len(allowed_departments) == 1
            else st.selectbox("Department scope", allowed_departments, key="chat_department")
        )
        st.caption(f"Search scope is restricted by your Entra role: {dept_filter}.")
    st.markdown(
        '<div class="small-muted">Examples: remote work policy · virus response procedure · employee availability</div>',
        unsafe_allow_html=True,
    )
    st.markdown("</div>", unsafe_allow_html=True)

    st.chat_input(
        "Processing your previous question..." if st.session_state.chat_busy
        else "Ask a question about your organization's documents...",
        key="chat_prompt",
        disabled=st.session_state.chat_busy,
        on_submit=queue_chat_query,
    )

    if st.session_state.pending_query:
        prompt = st.session_state.pending_query
        st.session_state.messages.append({"role": "user", "content": prompt})
        st.session_state.last_error = None

        try:
            with st.spinner("Searching documents and preparing a grounded answer..."):
                response = requests.post(
                    API_URL,
                    json={"query": prompt, "department": dept_filter},
                    headers=API_HEADERS,
                    timeout=(10, 120),
                )
                response.raise_for_status()
                try:
                    payload = response.json()
                except ValueError as exc:
                    raise ValueError("The chat API returned a response that is not valid JSON.") from exc

                answer = payload.get("answer")
                if not isinstance(answer, str) or not answer.strip():
                    raise ValueError("The chat API returned an empty answer. Check backend logs and provider response.")

                st.session_state.messages.append({"role": "assistant", "content": answer})
                st.session_state.last_sources = payload.get("sources") or []
                st.session_state.last_classification = payload.get("classification")
        except requests.Timeout:
            st.session_state.last_error = "The request timed out. The backend or model provider did not respond within 120 seconds."
        except requests.HTTPError as exc:
            detail = exc.response.text[:1500] if exc.response is not None else str(exc)
            request_id = (
                exc.response.headers.get("X-Request-ID")
                if exc.response is not None else None
            )
            suffix = f" Request ID: {request_id}" if request_id else ""
            st.session_state.last_error = f"Chat API error: {detail}{suffix}"
        except requests.RequestException as exc:
            st.session_state.last_error = f"Cannot connect to the backend at {API_URL}. Details: {exc}"
        except (ValueError, TypeError) as exc:
            st.session_state.last_error = str(exc)
        finally:
            st.session_state.pending_query = None
            st.session_state.chat_busy = False

        st.rerun()

    if not st.session_state.messages:
        st.markdown(
            """
            <div class="section-card" style="margin-top:1rem; text-align:center; padding:2.2rem 1.2rem;">
              <div style="font-size:2rem;">⌕</div>
              <h3 style="margin:.35rem 0;">What would you like to know?</h3>
              <p class="small-muted">Your answers are generated from indexed documents, with source references available for verification.</p>
            </div>
            """,
            unsafe_allow_html=True,
        )
        sample_prompts = [
            "What are the remote work policies?",
            "What should I do if a virus is detected?",
            "Summarize the health outbreak procedure.",
        ]
        for sample in sample_prompts:
            st.caption(f"• {sample}")
    else:
        for message in st.session_state.messages:
            with st.chat_message(message["role"]):
                st.markdown(message["content"])

    if st.session_state.last_error:
        st.error(st.session_state.last_error)

with source_col:
    st.markdown("### Source evidence")
    sources = st.session_state.last_sources
    classification = st.session_state.last_classification

    if classification:
        targets = classification.get("target_departments") or []
        st.markdown(
            f'<div class="section-card"><div class="eyebrow">Query routing</div>'
            f'<div style="font-size:1.05rem;font-weight:650;margin:.35rem 0;">{", ".join(targets) if targets else "No department identified"}</div>'
            f'<div class="small-muted">Ambiguous query: {"Yes" if classification.get("is_ambiguous") else "No"}</div></div>',
            unsafe_allow_html=True,
        )
        st.write("")

    if not sources:
        st.info("Source documents and retrieved chunks will appear here after a successful answer.")
    else:
        st.caption(f"{len(sources)} retrieved source chunk(s)")
        for index, source in enumerate(sources, start=1):
            filename = source.get("source_file") or "Unknown document"
            page = source.get("page_number", "N/A")
            department = source.get("department", "Unknown")
            with st.expander(f"{index}. {filename} · Page {page}", expanded=(index == 1)):
                st.caption(f"Department: {department}")
                st.caption(f"Chunk ID: {source.get('id', 'N/A')}")
                score = source.get("@search.rerankerScore")
                if score is not None:
                    st.caption(f"Semantic reranker score: {score:.3f}")
                st.text(source.get("content", "No chunk content returned."))

st.divider()
st.caption("Answers are limited to the documents available in the knowledge base. Verify important decisions against the cited source material.")
