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


def test_entra_department_app_role_derives_upload_and_chat_scope():
    identity = identity_from_claims({
        "sub": "department-user",
        "roles": ["Rag.Department.HR"],
    })
    assert identity.departments == frozenset({"HR"})
    authorize_ingestion(identity, "HR")
    assert authorize_chat_scope(identity, "All", ["HR", "Finance"]) == ["HR"]
    with pytest.raises(PermissionError):
        authorize_ingestion(identity, "Finance")


def test_entra_employee_role_can_search_all_but_cannot_upload():
    employee = identity_from_claims({
        "sub": "employee-user",
        "roles": ["Rag.Employee"],
    })
    assert employee.is_employee
    assert employee.departments == frozenset()
    assert authorize_chat_scope(employee, "All", ["IT", "Health", "HR", "Finance"]) == [
        "IT", "Health", "HR", "Finance"
    ]
    authorize_department_read(employee, "Finance")
    with pytest.raises(PermissionError):
        authorize_ingestion(employee, "HR")


def test_entra_admin_role_has_all_department_permissions():
    admin = identity_from_claims({"sub": "admin-user", "roles": ["Rag.Admin"]})
    assert admin.is_admin
    authorize_ingestion(admin, "Finance")
    assert authorize_chat_scope(admin, "All", ["IT", "HR"]) == ["IT", "HR"]


def test_jwt_identity_requires_the_api_delegated_scope(monkeypatch):
    import asyncio
    from types import SimpleNamespace

    import jwt
    from fastapi import HTTPException
    from fastapi.security import HTTPAuthorizationCredentials
    import backend.config as config
    from backend.identity import get_identity

    class FakeJwks:
        def __init__(self, url):
            self.url = url

        def get_signing_key_from_jwt(self, token):
            return SimpleNamespace(key="test-key")

    monkeypatch.setattr(config, "settings", SimpleNamespace(
        AUTH_MODE="jwt", AUTH_JWKS_URL="https://login.example/keys",
        AUTH_AUDIENCE="api-client", AUTH_ISSUER="https://issuer.example",
    ))
    monkeypatch.setattr(jwt, "PyJWKClient", FakeJwks)
    monkeypatch.setattr(jwt, "decode", lambda *args, **kwargs: {
        "sub": "user-1", "roles": ["rag.employee"], "scp": "openid profile",
    })
    credentials = HTTPAuthorizationCredentials(scheme="Bearer", credentials="test-token")
    with pytest.raises(HTTPException) as error:
        asyncio.run(get_identity(credentials))
    assert error.value.status_code == 403
