import pytest

from backend.departments import (
    DEPARTMENTS,
    build_department_filter,
    normalize_department,
    validate_target_departments,
)


def test_department_registry_is_canonical_and_case_insensitive():
    assert DEPARTMENTS == ("IT", "Health", "HR", "Finance")
    assert normalize_department(" hr ") == "HR"
    assert normalize_department("ALL", allow_all=True) == "All"


@pytest.mark.parametrize("value", ["", "Sales", None, "All"])
def test_unknown_department_is_rejected(value):
    with pytest.raises(ValueError):
        normalize_department(value)


@pytest.mark.parametrize("values", [None, [], ["Sales"], ["IT", "it"], ["IT"] * 5])
def test_invalid_classifier_scope_fails_closed(values):
    with pytest.raises(ValueError):
        validate_target_departments(values)


def test_search_filter_always_contains_active_and_explicit_department_scope():
    result = build_department_filter(["IT", "Finance"])
    assert "is_active eq true" in result
    assert "department eq 'IT'" in result
    assert "department eq 'Finance'" in result
    assert " or " in result


def test_empty_search_scope_never_creates_broad_filter():
    with pytest.raises(ValueError):
        build_department_filter([])
