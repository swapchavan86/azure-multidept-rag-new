locals {
  entra_api_roles = {
    "rag.admin"            = "11111111-1111-4111-8111-111111111111"
    "rag.employee"         = "22222222-2222-4222-8222-222222222222"
    "rag.department.it"    = "33333333-3333-4333-8333-333333333333"
    "rag.department.health"= "44444444-4444-4444-8444-444444444444"
    "rag.department.hr"    = "55555555-5555-4555-8555-555555555555"
    "rag.department.finance" = "66666666-6666-4666-8666-666666666666"
  }
  entra_role_assignments = {
    for assignment in var.entra_role_assignments :
    "${assignment.principal_object_id}-${assignment.role_value}" => assignment
  }
}

resource "azuread_application" "api" {
  display_name     = var.entra_api_display_name
  sign_in_audience = "AzureADMyOrg"
  identifier_uris  = [var.entra_api_identifier_uri]

  api {
    requested_access_token_version = 2
    oauth2_permission_scope {
      admin_consent_description  = "Allow the application to access the Multi-Department RAG API as the signed-in user."
      admin_consent_display_name = "Access Multi-Department RAG API"
      enabled                    = true
      id                         = "77777777-7777-4777-8777-777777777777"
      type                       = "User"
      user_consent_description   = "Allow this application to access the Multi-Department RAG API on your behalf."
      user_consent_display_name  = "Access Multi-Department RAG API"
      value                      = "access_as_user"
    }
  }

  app_role {
    allowed_member_types = ["User"]
    description          = "Administrator: upload and search across all departments."
    display_name         = "RAG Administrator"
    enabled              = true
    id                   = local.entra_api_roles["rag.admin"]
    value                = "rag.admin"
  }
  app_role {
    allowed_member_types = ["User"]
    description          = "Employee: chat across all departments; no document upload."
    display_name         = "RAG Employee"
    enabled              = true
    id                   = local.entra_api_roles["rag.employee"]
    value                = "rag.employee"
  }
  app_role {
    allowed_member_types = ["User"]
    description          = "Upload and search IT department documents."
    display_name         = "RAG IT Department"
    enabled              = true
    id                   = local.entra_api_roles["rag.department.it"]
    value                = "rag.department.it"
  }
  app_role {
    allowed_member_types = ["User"]
    description          = "Upload and search Health department documents."
    display_name         = "RAG Health Department"
    enabled              = true
    id                   = local.entra_api_roles["rag.department.health"]
    value                = "rag.department.health"
  }
  app_role {
    allowed_member_types = ["User"]
    description          = "Upload and search HR department documents."
    display_name         = "RAG HR Department"
    enabled              = true
    id                   = local.entra_api_roles["rag.department.hr"]
    value                = "rag.department.hr"
  }
  app_role {
    allowed_member_types = ["User"]
    description          = "Upload and search Finance department documents."
    display_name         = "RAG Finance Department"
    enabled              = true
    id                   = local.entra_api_roles["rag.department.finance"]
    value                = "rag.department.finance"
  }
}

resource "azuread_service_principal" "api" {
  client_id = azuread_application.api.client_id
}

resource "azuread_application" "frontend" {
  display_name                   = var.entra_client_display_name
  sign_in_audience               = "AzureADMyOrg"
  fallback_public_client_enabled = true

  public_client {
    redirect_uris = var.entra_redirect_uris
  }

  required_resource_access {
    resource_app_id = azuread_application.api.client_id
    resource_access {
      id   = "77777777-7777-4777-8777-777777777777"
      type = "Scope"
    }
  }
}

resource "azuread_service_principal" "frontend" {
  client_id = azuread_application.frontend.client_id
}

resource "azuread_app_role_assignment" "department_access" {
  for_each = local.entra_role_assignments

  app_role_id         = azuread_application.api.app_role_ids[each.value.role_value]
  principal_object_id = each.value.principal_object_id
  resource_object_id  = azuread_service_principal.api.object_id
}
