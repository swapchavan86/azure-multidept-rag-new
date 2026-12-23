from backend.chunking import process_document_chunks


def _chunks(department, filename="policy.pdf"):
    return process_document_chunks(
        [{"page_number": 1, "text": "A policy statement with enough text to create one chunk."}],
        department,
        filename,
        "recursive",
    )


def test_chunk_ids_are_stable_for_same_department_and_document():
    first = _chunks("HR")
    second = _chunks("HR")

    assert [item["id"] for item in first] == [item["id"] for item in second]


def test_chunk_ids_are_isolated_between_departments():
    hr_ids = {item["id"] for item in _chunks("HR")}
    it_ids = {item["id"] for item in _chunks("IT")}

    assert hr_ids.isdisjoint(it_ids)
