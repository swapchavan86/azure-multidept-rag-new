import uuid

from backend.observability import normalize_request_id


def test_valid_request_id_is_normalized():
    value = "A0B1C2D3-E4F5-4678-9012-3456789ABCDE"
    assert normalize_request_id(value) == str(uuid.UUID(value))


def test_invalid_or_missing_request_id_is_replaced():
    for value in (None, "", "not-a-uuid"):
        generated = normalize_request_id(value)
        assert generated == str(uuid.UUID(generated))
