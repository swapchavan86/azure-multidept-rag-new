import pytest

from backend.chunking import chunk_fixed, chunk_recursive


def test_recursive_chunking_applies_overlap_between_chunks():
    text = " ".join(f"sentence-{index:03d}" for index in range(80))

    chunks = chunk_recursive(text, max_chars=100, overlap=20)

    assert len(chunks) > 1
    assert all(len(chunk) <= 100 for chunk in chunks)
    assert any(
        chunks[index][-10:] in chunks[index + 1]
        for index in range(len(chunks) - 1)
    )


def test_recursive_chunking_preserves_all_non_whitespace_content():
    text = " ".join(f"token-{index:03d}" for index in range(100))

    chunks = chunk_recursive(text, max_chars=90, overlap=15)
    reconstructed_tokens = {
        token for chunk in chunks for token in chunk.split()
    }

    assert reconstructed_tokens == set(text.split())


def test_recursive_chunking_handles_long_unbroken_text_with_limit():
    text = "x" * 257

    chunks = chunk_recursive(text, max_chars=64, overlap=12)

    assert all(len(chunk) <= 64 for chunk in chunks)
    assert "".join(
        chunk if index == 0 else chunk[12:]
        for index, chunk in enumerate(chunks)
    ) == text


def test_recursive_chunking_handles_empty_and_invalid_parameters():
    assert chunk_recursive("") == []
    assert chunk_recursive("  ") == []
    with pytest.raises(ValueError):
        chunk_recursive("text", max_chars=0)
    with pytest.raises(ValueError):
        chunk_recursive("text", max_chars=10, overlap=10)


def test_fixed_chunking_rejects_invalid_overlap():
    with pytest.raises(ValueError):
        chunk_fixed("some text", size=10, overlap=10)
