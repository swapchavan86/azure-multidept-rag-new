from datetime import datetime, timezone
from types import SimpleNamespace

from backend.documents import list_indexed_documents


class FakeSearch:
    def __init__(self, items):
        self.items = items
        self.kwargs = None
    def search(self, **kwargs):
        self.kwargs = kwargs
        return iter(self.items)


class FakeBlob:
    def __init__(self, properties=None, error=None):
        self.properties = properties
        self.error = error
    def get_blob_properties(self):
        if self.error:
            raise self.error
        return self.properties


class FakeBlobService:
    def __init__(self, blobs):
        self.blobs = blobs
        self.requested = []
    def get_blob_client(self, container, blob):
        self.requested.append((container, blob))
        return self.blobs[blob]


def test_catalogue_returns_distinct_active_documents_with_blob_metadata():
    stamp = datetime(2026, 12, 26, 10, 0, tzinfo=timezone.utc)
    search = FakeSearch([
        {"source_file": "policy.pdf", "department": "HR", "document_version": "v1"},
        {"source_file": "policy.pdf", "department": "HR", "document_version": "v1"},
        {"source_file": "guide.docx", "department": "IT", "document_version": "v2"},
    ])
    blobs = FakeBlobService({
        "HR/policy.pdf": FakeBlob(SimpleNamespace(size=1024, last_modified=stamp)),
        "IT/guide.docx": FakeBlob(SimpleNamespace(size=2048, last_modified=stamp)),
    })
    settings = SimpleNamespace(
        AZURE_BLOB_CONTAINER_NAME="documents",
        AZURE_SEARCH_ENDPOINT="https://search",
        AZURE_SEARCH_INDEX_NAME="index",
        AZURE_SEARCH_ADMIN_KEY="key",
        AZURE_STORAGE_CONNECTION_STRING="connection",
    )
    result = list_indexed_documents(settings, blobs, "All", search)
    assert len(result) == 2
    by_name = {item["filename"]: item for item in result}
    assert by_name["guide.docx"]["size_bytes"] == 2048
    assert by_name["guide.docx"]["status"] == "indexed"
    assert by_name["policy.pdf"]["chunk_count"] == 2
    assert by_name["policy.pdf"]["uploaded_at"] == stamp.isoformat()
    assert search.kwargs["filter"] == "is_active eq true"


def test_catalogue_department_filter_is_applied():
    search = FakeSearch([])
    settings = SimpleNamespace(
        AZURE_BLOB_CONTAINER_NAME="documents",
        AZURE_SEARCH_ENDPOINT="https://search",
        AZURE_SEARCH_INDEX_NAME="index",
        AZURE_SEARCH_ADMIN_KEY="key",
        AZURE_STORAGE_CONNECTION_STRING="connection",
    )
    list_indexed_documents(settings, FakeBlobService({}), "HR", search)
    assert search.kwargs["filter"] == "is_active eq true and department eq 'HR'"


def test_catalogue_marks_missing_active_blob():
    from azure.core.exceptions import ResourceNotFoundError
    search = FakeSearch([{"source_file": "missing.pdf", "department": "HR"}])
    blobs = FakeBlobService({"HR/missing.pdf": FakeBlob(error=ResourceNotFoundError("missing"))})
    settings = SimpleNamespace(
        AZURE_BLOB_CONTAINER_NAME="documents",
        AZURE_SEARCH_ENDPOINT="https://search",
        AZURE_SEARCH_INDEX_NAME="index",
        AZURE_SEARCH_ADMIN_KEY="key",
        AZURE_STORAGE_CONNECTION_STRING="connection",
    )
    result = list_indexed_documents(settings, blobs, "HR", search)
    assert result[0]["status"] == "blob_missing"
    assert result[0]["size_bytes"] is None
