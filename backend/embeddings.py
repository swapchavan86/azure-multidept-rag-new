"""Gemini embedding adapter; model and vector dimensions are environment-configurable."""
from google import genai
from google.genai import types

from backend.config import settings


def embed_texts(texts: list[str], app_settings=settings, client=None) -> list[list[float]]:
    if not texts:
        return []
    if client is None:
        client = genai.Client(api_key=app_settings.GEMINI_API_KEY)
    response = client.models.embed_content(
        model=app_settings.GEMINI_EMBEDDING_MODEL,
        contents=texts if len(texts) > 1 else texts[0],
        config=types.EmbedContentConfig(
            output_dimensionality=app_settings.GEMINI_EMBEDDING_DIMENSIONS
        ),
    )
    embeddings = response.embeddings or []
    if len(embeddings) != len(texts):
        raise RuntimeError("Embedding provider returned an unexpected number of vectors.")
    vectors = [item.values for item in embeddings]
    if any(len(vector) != app_settings.GEMINI_EMBEDDING_DIMENSIONS for vector in vectors):
        raise RuntimeError("Embedding provider returned vectors with an unexpected dimension.")
    return vectors
