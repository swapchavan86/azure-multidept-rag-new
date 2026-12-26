def test_document_catalogue_route_is_registered():
    from backend.main import app
    assert "/api/documents" in [route.path for route in app.routes]
