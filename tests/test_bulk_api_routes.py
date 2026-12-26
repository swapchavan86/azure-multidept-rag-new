def test_bulk_ingestion_routes_are_registered_before_dynamic_status_route():
    from backend.main import app

    paths = [route.path for route in app.routes]
    assert "/api/ingest/bulk" in paths
    assert "/api/ingest/status/bulk" in paths
    assert paths.index("/api/ingest/status/bulk") < paths.index("/api/ingest/status/{job_id}")


def test_bulk_upload_configuration_has_safe_defaults():
    from backend.config import settings

    assert settings.MAX_BULK_FILES >= 1
    assert settings.MAX_BULK_UPLOAD_BYTES >= settings.MAX_BULK_FILES * 1024 * 1024
    assert settings.INGESTION_EMBEDDING_BATCH_SIZE >= 1
    assert settings.INGESTION_SEARCH_BATCH_SIZE >= 1
    assert isinstance(settings.MALWARE_SCAN_ENABLED, bool)
