"""Request correlation helpers shared by API middleware and tests."""

import uuid


def normalize_request_id(value: str | None) -> str:
    """Accept a UUID request ID or generate a new unguessable correlation ID."""
    if value:
        try:
            return str(uuid.UUID(value))
        except (ValueError, TypeError, AttributeError):
            pass
    return str(uuid.uuid4())
