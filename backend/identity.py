"""Authentication and department-level authorization for API requests."""

from dataclasses import dataclass
import secrets
from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from backend.departments import DEPARTMENTS, normalize_department, validate_target_departments

_bearer = HTTPBearer(auto_error=False)


@dataclass(frozen=True)
class IdentityContext:
    subject: str
    roles: frozenset[str]
    departments: frozenset[str]

    @property
    def is_admin(self) -> bool:
        return "rag.admin" in self.roles

    @property
    def is_employee(self) -> bool:
        return "rag.employee" in self.roles


def _as_string_set(value, claim_name: str) -> frozenset[str]:
    if value is None:
        return frozenset()
    if isinstance(value, str):
        values = [value]
    elif isinstance(value, list) and all(isinstance(item, str) for item in value):
        values = value
    else:
        raise ValueError(f"Invalid {claim_name} claim.")
    return frozenset(item.strip() for item in values if item.strip())


def identity_from_claims(claims: dict) -> IdentityContext:
    subject = claims.get("sub")
    if not isinstance(subject, str) or not subject.strip():
        raise ValueError("Token is missing a valid subject claim.")
    roles = frozenset(
        role.casefold() for role in
        _as_string_set(claims.get("roles", claims.get("role")), "roles")
    )
    raw_departments = _as_string_set(
        claims.get("departments", claims.get("department")), "departments"
    )
    role_departments = {
        role.removeprefix("rag.department.").upper()
        for role in roles if role.startswith("rag.department.")
    }
    combined_departments = set(raw_departments) | role_departments
    departments = (
        frozenset(validate_target_departments(list(combined_departments)))
        if combined_departments else frozenset()
    )
    return IdentityContext(subject.strip(), roles, departments)


def authorize_ingestion(identity: IdentityContext, department: str) -> None:
    department = normalize_department(department)
    department_role = f"rag.department.{department.casefold()}"
    if not identity.is_admin and "rag.ingest" not in identity.roles and department_role not in identity.roles:
        raise PermissionError("The caller does not have document-ingestion permission.")
    if not identity.is_admin and department not in identity.departments:
        raise PermissionError("The caller is not authorized for this department.")


def authorize_department_read(identity: IdentityContext, department: str) -> None:
    department = normalize_department(department)
    if not identity.is_admin and not identity.is_employee and department not in identity.departments:
        raise PermissionError("The caller is not authorized for this department.")


def authorize_chat_scope(
    identity: IdentityContext, requested_department: str, classified_departments: list
) -> list[str]:
    requested = normalize_department(requested_department, allow_all=True)
    classified = validate_target_departments(classified_departments)
    if requested != "All":
        if not identity.is_admin and not identity.is_employee and requested not in identity.departments:
            raise PermissionError("The caller is not authorized for this department.")
        return [requested]
    if identity.is_employee:
        return list(DEPARTMENTS)
    if identity.is_admin:
        return classified
    allowed = [department for department in classified if department in identity.departments]
    if not allowed:
        raise PermissionError("The query does not resolve to a department available to the caller.")
    return allowed


async def get_identity(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer),
) -> IdentityContext:
    from backend.config import settings

    if credentials is None or credentials.scheme.lower() != "bearer":
        raise HTTPException(status_code=401, detail="Bearer authentication is required.")

    token = credentials.credentials
    if settings.AUTH_MODE == "local":
        expected = settings.LOCAL_DEMO_TOKEN or ""
        if not secrets.compare_digest(token, expected):
            raise HTTPException(status_code=401, detail="Invalid local demo token.")
        roles = _as_string_set(settings.LOCAL_DEMO_ROLES, "local roles")
        departments = _as_string_set(settings.LOCAL_DEMO_DEPARTMENTS, "local departments")
        try:
            canonical = validate_target_departments(list(departments))
        except ValueError as exc:
            raise HTTPException(status_code=500, detail="Local demo department configuration is invalid.") from exc
        return IdentityContext(
            settings.LOCAL_DEMO_SUBJECT,
            roles,
            frozenset(canonical),
        )

    try:
        import jwt
        from jwt import PyJWKClient, PyJWKClientConnectionError, PyJWKClientError
        jwks = PyJWKClient(settings.AUTH_JWKS_URL)
        signing_key = jwks.get_signing_key_from_jwt(token).key
        claims = jwt.decode(
            token,
            signing_key,
            algorithms=["RS256"],
            audience=settings.AUTH_AUDIENCE,
            issuer=settings.AUTH_ISSUER,
            options={"require": ["exp", "iat", "sub"]},
        )
        scopes = set((claims.get("scp") or "").split())
        if "access_as_user" not in scopes:
            raise HTTPException(status_code=403, detail="Token is missing the required API delegated scope.")
        return identity_from_claims(claims)
    except HTTPException:
        raise
    except PyJWKClientConnectionError as exc:
        raise HTTPException(status_code=503, detail="Identity provider is temporarily unavailable.") from exc
    except (jwt.PyJWTError, PyJWKClientError, ValueError) as exc:
        raise HTTPException(status_code=401, detail="Bearer token is invalid or expired.") from exc
    except Exception as exc:
        raise HTTPException(status_code=503, detail="Identity validation is temporarily unavailable.") from exc
