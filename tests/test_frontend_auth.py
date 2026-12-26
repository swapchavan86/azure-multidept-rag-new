import os

import streamlit as st

from frontend.api_client import api_headers


def test_local_demo_api_header_uses_configured_token(monkeypatch):
    monkeypatch.setenv("AUTH_MODE", "local")
    monkeypatch.setenv("RAG_API_TOKEN", "local-secret")
    assert api_headers() == {"Authorization": "Bearer local-secret"}


def test_entra_api_header_uses_session_access_token(monkeypatch):
    monkeypatch.setenv("AUTH_MODE", "jwt")
    st.session_state["entra_access_token"] = "entra-access-token"
    try:
        assert api_headers() == {"Authorization": "Bearer entra-access-token"}
    finally:
        st.session_state.pop("entra_access_token", None)
