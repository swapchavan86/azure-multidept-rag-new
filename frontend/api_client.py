"""Shared API bearer headers for local demo and Microsoft Entra access tokens."""
import os
import streamlit as st


def api_headers() -> dict[str, str]:
    if os.getenv("AUTH_MODE", "local").casefold() == "local":
        token = os.getenv("RAG_API_TOKEN", "").strip()
    else:
        token = str(st.session_state.get("entra_access_token", "")).strip()
    return {"Authorization": f"Bearer {token}"} if token else {}
