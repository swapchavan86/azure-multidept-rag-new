from types import SimpleNamespace
import pytest
from backend.embeddings import embed_texts


class FakeModels:
    def __init__(self, vectors):
        self.vectors = vectors
        self.kwargs = None
    def embed_content(self, **kwargs):
        self.kwargs = kwargs
        return SimpleNamespace(embeddings=[SimpleNamespace(values=v) for v in self.vectors])


class FakeClient:
    def __init__(self, vectors):
        self.models = FakeModels(vectors)


def test_embedding_uses_configured_model_and_dimensions():
    settings = SimpleNamespace(GEMINI_API_KEY="test-key",
        GEMINI_EMBEDDING_MODEL="gemini-custom-embedding", GEMINI_EMBEDDING_DIMENSIONS=3)
    client = FakeClient([[0.1, 0.2, 0.3], [0.4, 0.5, 0.6]])
    vectors = embed_texts(["one", "two"], settings, client)
    assert vectors == [[0.1, 0.2, 0.3], [0.4, 0.5, 0.6]]
    assert client.models.kwargs["model"] == "gemini-custom-embedding"
    assert client.models.kwargs["config"].output_dimensionality == 3


def test_embedding_rejects_wrong_vector_dimensions():
    settings = SimpleNamespace(GEMINI_API_KEY="test-key",
        GEMINI_EMBEDDING_MODEL="gemini-custom-embedding", GEMINI_EMBEDDING_DIMENSIONS=3)
    with pytest.raises(RuntimeError, match="unexpected dimension"):
        embed_texts(["one"], settings, FakeClient([[0.1, 0.2]]))
