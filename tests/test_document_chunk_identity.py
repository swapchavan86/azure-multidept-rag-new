from backend.chunking import process_document_chunks


def _chunks(department, filename="policy.pdf", content_hash="a" * 64):
    return process_document_chunks(
        [{"page_number": 1, "text": "A policy statement with enough text to create one chunk."}],
        department,
        filename,
        "recursive",
        content_hash,
    )


def test_chunk_ids_are_stable_for_same_department_document_and_version():
    first = _chunks("HR")
    second = _chunks("HR")

    assert [item["id"] for item in first] == [item["id"] for item in second]


def test_chunk_ids_are_isolated_between_departments():
    hr_ids = {item["id"] for item in _chunks("HR")}
    it_ids = {item["id"] for item in _chunks("IT")}

    assert hr_ids.isdisjoint(it_ids)


def test_updated_content_hash_creates_a_new_chunk_identity():
    old_ids = {item["id"] for item in _chunks("HR", content_hash="a" * 64)}
    new_ids = {item["id"] for item in _chunks("HR", content_hash="b" * 64)}

    assert old_ids.isdisjoint(new_ids)


def test_chunks_carry_version_metadata_and_start_inactive():
    chunk = _chunks("HR")[0]

    assert chunk["content_hash"] == "a" * 64
    assert chunk["document_version"] == "a" * 16
    assert chunk["is_active"] is False
