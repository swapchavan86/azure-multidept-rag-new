"""Canonical department registry and fail-closed search-scope validation."""

DEPARTMENTS = ("IT", "Health", "HR", "Finance")
_DEPARTMENT_LOOKUP = {name.casefold(): name for name in DEPARTMENTS}


def normalize_department(value: str, *, allow_all: bool = False) -> str:
    if not isinstance(value, str):
        raise ValueError("Department must be a string.")
    normalized = value.strip()
    if allow_all and normalized.casefold() == "all":
        return "All"
    canonical = _DEPARTMENT_LOOKUP.get(normalized.casefold())
    if canonical is None:
        raise ValueError(f"Unknown department: {normalized or '<empty>'}.")
    return canonical


def validate_target_departments(values) -> list[str]:
    if not isinstance(values, list) or not values:
        raise ValueError("Department classifier returned no valid scope; retrieval was stopped.")
    if len(values) > len(DEPARTMENTS):
        raise ValueError("Department classifier returned too many departments.")
    normalized = [normalize_department(value) for value in values]
    if len(set(normalized)) != len(normalized):
        raise ValueError("Department classifier returned duplicate departments.")
    return normalized


def build_department_filter(values) -> str:
    departments = validate_target_departments(values)
    active_filter = "(is_active eq true or is_active eq null)"
    department_filters = " or ".join(
        f"department eq '{department}'" for department in departments
    )
    return f"{active_filter} and ({department_filters})"
