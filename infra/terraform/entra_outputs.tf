output "entra_tenant_id" {
  value = var.tenant_id
}

output "entra_api_client_id" {
  value = azuread_application.api.client_id
}

output "entra_api_audience" {
  value = azuread_application.api.client_id
}

output "entra_api_identifier_uri" {
  value = var.entra_api_identifier_uri
}

output "entra_api_scope" {
  value = "${var.entra_api_identifier_uri}/access_as_user"
}

output "entra_frontend_client_id" {
  value = azuread_application.frontend.client_id
}

output "entra_api_issuer" {
  value = "https://login.microsoftonline.com/${var.tenant_id}/v2.0"
}

output "entra_api_jwks_url" {
  value = "https://login.microsoftonline.com/${var.tenant_id}/discovery/v2.0/keys"
}
