"""Shared API authentication headers for the Streamlit frontend."""
import os


def api_headers() -> dict[str, str]:
    token = os.getenv("RAG_API_TOKEN", "").strip()
    return {"Authorization": f"Bearer {token}"} if token else {}
