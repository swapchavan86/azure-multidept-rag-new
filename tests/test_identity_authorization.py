import pytest

from backend.identity import (
    IdentityContext,
    authorize_chat_scope,
    authorize_department_read,
    authorize_ingestion,
    identity_from_claims,
)


def _identity(roles=("rag.user",), departments=("HR",)):
    return IdentityContext("user-1", frozenset(roles), frozenset(departments))


def test_identity_claims_are_validated_and_normalized():
    identity = identity_from_claims({
        "sub": " user-1 ",
        "roles": ["rag.ingest"],
        "departments": ["hr", "IT"],
    })
    assert identity.subject == "user-1"
    assert identity.departments == frozenset({"HR", "IT"})
    assert identity.roles == frozenset({"rag.ingest"})


@pytest.mark.parametrize(
    "claims",
    [
        {},
        {"sub": "", "departments": ["HR"]},
        {"sub": "user", "departments": ["Sales"]},
        {"sub": "user", "roles": {"rag.admin"}},
    ],
)
def test_invalid_identity_claims_are_rejected(claims):
    with pytest.raises(ValueError):
        identity_from_claims(claims)


def test_chat_scope_is_restricted_to_authorized_departments():
    identity = _identity(departments=("HR", "IT"))
    assert authorize_chat_scope(identity, "All", ["HR", "Finance"]) == ["HR"]
    assert authorize_chat_scope(identity, "it", ["IT"]) == ["IT"]


def test_chat_scope_rejects_department_escalation():
    with pytest.raises(PermissionError):
        authorize_chat_scope(_identity(), "Finance", ["Finance"])
    with pytest.raises(PermissionError):
        authorize_chat_scope(_identity(), "All", ["IT"])


def test_admin_can_access_any_valid_department():
    admin = _identity(roles=("rag.admin",), departments=())
    assert authorize_chat_scope(admin, "All", ["IT", "Finance"]) == ["IT", "Finance"]
    authorize_ingestion(admin, "Finance")
    authorize_department_read(admin, "IT")


def test_ingestion_requires_role_and_department_scope():
    with pytest.raises(PermissionError):
        authorize_ingestion(_identity(), "HR")
    ingest_user = _identity(roles=("rag.ingest",), departments=("HR",))
    authorize_ingestion(ingest_user, "HR")
    with pytest.raises(PermissionError):
        authorize_ingestion(ingest_user, "IT")


def test_read_scope_rejects_cross_department_access():
    with pytest.raises(PermissionError):
        authorize_department_read(_identity(), "Finance")
