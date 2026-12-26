"""Read-only catalogue of active indexed documents with metadata from Blob Storage."""
from datetime import datetime, timezone

from azure.core.credentials import AzureKeyCredential
from azure.search.documents import SearchClient
from azure.storage.blob import BlobServiceClient

from backend.config import settings as default_settings


def list_indexed_documents(
    app_settings=default_settings,
    blob_service=None,
    department: str = "All",
    search_client=None,
) -> list[dict]:
    if blob_service is None:
        blob_service = BlobServiceClient.from_connection_string(
            app_settings.AZURE_STORAGE_CONNECTION_STRING
        )
    if search_client is None:
        search_client = SearchClient(
            endpoint=app_settings.AZURE_SEARCH_ENDPOINT,
            index_name=app_settings.AZURE_SEARCH_INDEX_NAME,
            credential=AzureKeyCredential(app_settings.AZURE_SEARCH_ADMIN_KEY),
        )

    filter_parts = ["is_active eq true"]
    if department != "All":
        escaped = department.replace("'", "''")
        filter_parts.append(f"department eq '{escaped}'")
    results = search_client.search(
        search_text="*",
        filter=" and ".join(filter_parts),
        select=["source_file", "department", "document_version"],
        top=1000,
    )

    documents = {}
    for item in results:
        filename = item.get("source_file")
        dept = item.get("department")
        if not isinstance(filename, str) or not filename or not isinstance(dept, str):
            continue
        key = (dept, filename)
        entry = documents.setdefault(key, {
            "filename": filename,
            "department": dept,
            "document_version": item.get("document_version"),
            "chunk_count": 0,
        })
        entry["chunk_count"] += 1
        if not entry.get("document_version"):
            entry["document_version"] = item.get("document_version")

    output = []
    for (dept, filename), entry in documents.items():
        blob_name = f"{dept}/{filename}"
        blob = blob_service.get_blob_client(
            container=app_settings.AZURE_BLOB_CONTAINER_NAME,
            blob=blob_name,
        )
        try:
            properties = blob.get_blob_properties()
            uploaded_at = properties.last_modified
            if uploaded_at and uploaded_at.tzinfo is None:
                uploaded_at = uploaded_at.replace(tzinfo=timezone.utc)
            size_bytes = getattr(properties, "size", None)
            if size_bytes is None:
                size_bytes = getattr(properties, "content_length", None)
            status = "indexed"
        except Exception as exc:
            from azure.core.exceptions import ResourceNotFoundError
            if not isinstance(exc, ResourceNotFoundError):
                raise
            uploaded_at = None
            size_bytes = None
            status = "blob_missing"

        output.append({
            **entry,
            "uploaded_at": uploaded_at.isoformat() if uploaded_at else None,
            "size_bytes": size_bytes,
            "status": status,
        })

    return sorted(output, key=lambda item: (item["department"].casefold(), item["filename"].casefold()))
