variable "subscription_id" {
  description = "Azure subscription ID used by the existing AzureRM resources."
  type        = string
}

variable "tenant_id" {
  description = "Microsoft Entra tenant ID."
  type        = string
}

variable "entra_api_display_name" {
  description = "Display name for the backend API app registration."
  type        = string
  default     = "MultiDepartmentRag-API"
}

variable "entra_client_display_name" {
  description = "Display name for the Streamlit public client app registration."
  type        = string
  default     = "MultiDepartmentRag-Streamlit"
}

variable "entra_api_identifier_uri" {
  description = "Globally unique App ID URI, e.g. api://<tenant-specific-name>."
  type        = string
}

variable "entra_redirect_uris" {
  description = "Exact redirect URIs configured for the Streamlit MSAL public client."
  type        = list(string)
  default     = ["http://localhost:8501/oauth2callback"]
}

variable "entra_role_assignments" {
  description = "App role assignments to Entra user or group object IDs. Assign department roles to department groups."
  type = list(object({
    principal_object_id = string
    role_value          = string
  }))
  default = []
}
