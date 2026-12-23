provider "azurerm" {
  features {
  }
  subscription_id                 = "61adb8bc-8d05-4db5-b188-034d2e1a8f3b"
  environment                     = "public"
  use_msi                         = false
  use_cli                         = true
  use_oidc                        = false
  resource_provider_registrations = "none"
}
