import json
import uuid

import pytest

from backend.ingestion.worker import parse_message_content


def _payload(**overrides):
    job_id = str(uuid.uuid4())
    payload = {
        "job_id": job_id,
        "blob_name": f"ingestion-pending/{job_id}/policy.pdf",
        "filename": "policy.pdf",
        "department": "HR",
        "chunk_strategy": "recursive",
    }
    payload.update(overrides)
    return payload


def test_queue_message_payload_is_validated_and_normalized():
    payload = _payload(department="hr")
    parsed = parse_message_content(json.dumps(payload))
    assert parsed["department"] == "HR"
    assert parsed["job_id"] == payload["job_id"]


@pytest.mark.parametrize(
    "content",
    [
        "{not-json",
        "[]",
        json.dumps({}),
        json.dumps(_payload(job_id="../bad")),
        json.dumps(_payload(filename="../policy.pdf")),
        json.dumps(_payload(department="Sales")),
        json.dumps(_payload(chunk_strategy="unknown")),
        json.dumps(_payload(chunk_strategy=[])),
        json.dumps(_payload(chunk_strategy={"unexpected": "object"})),
        json.dumps(_payload(blob_name="documents/other.pdf")),
    ],
)
def test_invalid_queue_message_payload_is_rejected(content):
    with pytest.raises(ValueError):
        parse_message_content(content)


def test_queue_payload_rejects_windows_path_traversal():
    with pytest.raises(ValueError):
        parse_message_content(json.dumps(_payload(filename="..\\secret.pdf")))
