import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def test_arm_template_contains_optional_entra_app_registration_deployment():
    template = json.loads((ROOT / "infra" / "arm" / "template.json").read_text(encoding="utf-8"))
    deployment = next(
        resource for resource in template["resources"]
        if resource["type"] == "Microsoft.Resources/deploymentScripts"
    )
    assert deployment["condition"] == "[parameters('deployEntraApplications')]"
    assert deployment["identity"]["type"] == "UserAssigned"
    script = deployment["properties"]["scriptContent"]
    for role in (
        "rag.admin", "rag.employee", "rag.department.it",
        "rag.department.health", "rag.department.hr", "rag.department.finance",
    ):
        assert role in script
    assert "access_as_user" in script
    assert "jwksUrl" in script
    assert "appRoleAssignedTo" in script
    assert "entraRoleAssignments" in template["parameters"]


def test_terraform_declares_api_and_public_client_applications_and_roles():
    root = ROOT / "infra" / "terraform"
    terraform = (root / "entra.tf").read_text(encoding="utf-8")
    variables = (root / "variables.tf").read_text(encoding="utf-8")
    outputs = (root / "entra_outputs.tf").read_text(encoding="utf-8")
    assert 'resource "azuread_application" "api"' in terraform
    assert 'resource "azuread_application" "frontend"' in terraform
    assert 'resource "azuread_app_role_assignment" "department_access"' in terraform
    assert 'value                = "rag.admin"' in terraform
    assert 'value                = "rag.employee"' in terraform
    assert "variable \"tenant_id\"" in variables
    assert "tenant_id = var.tenant_id" in (root / "provider.tf").read_text(encoding="utf-8")
    assert "var.subscription_id" in (root / "provider.tf").read_text(encoding="utf-8")
    assert "entra_api_audience" in outputs
    assert "entra_frontend_client_id" in outputs
