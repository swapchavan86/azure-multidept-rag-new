# Microsoft Entra ID setup

This project uses two Entra app registrations and delegated API access tokens:

- **API registration** exposes the `access_as_user` delegated scope and the application roles below.
- **Streamlit registration** is a public client using the MSAL authorization-code flow with PKCE. It does not require a client secret.
- FastAPI validates the access token signature, issuer, audience, expiry and the `access_as_user` scope. Department authorization is enforced again by the API and retrieval query; hiding a UI page is not treated as a security boundary.

## Access model

| Entra app role | Upload | Chat retrieval | Knowledge Base |
|---|---|---|---|
| `rag.admin` | All departments; department selector shown | Any department / classifier scope | All departments |
| `rag.department.it` | IT only; no department selector | IT only | IT only |
| `rag.department.health` | Health only | Health only | Health only |
| `rag.department.hr` | HR only | HR only | HR only |
| `rag.department.finance` | Finance only | Finance only | Finance only |
| `rag.employee` | No | All configured departments on every query | No |

Assign one department role to each department user. If a user is assigned multiple department roles, the UI offers only those assigned departments and the API enforces the same set. Prefer assigning roles to Entra security groups rather than individually managing large user lists.

## Option A: Terraform (recommended)

The Terraform configuration creates the API and Streamlit app registrations, service principals, delegated API scope, six app roles and optional group/user role assignments.

1. Sign in with an Entra account that has permission to manage app registrations and app role assignments (typically Application Administrator or Global Administrator). The identity used for role assignments also needs the corresponding Microsoft Graph permissions.
2. Set the subscription and tenant values in an untracked `terraform.tfvars` file. Set `entra_api_identifier_uri` to a unique URI in your tenant.

Example `infra/terraform/terraform.tfvars`:

```hcl
subscription_id          = "<azure-subscription-id>"
tenant_id                = "<entra-tenant-id>"
entra_api_identifier_uri = "api://<unique-tenant-app-uri>"
entra_redirect_uris      = ["http://localhost:8501/oauth2callback"]

# Use Entra group object IDs. Replace the examples with real group object IDs.
entra_role_assignments = [
  { principal_object_id = "<rag-admin-group-object-id>", role_value = "rag.admin" },
  { principal_object_id = "<it-group-object-id>", role_value = "rag.department.it" },
  { principal_object_id = "<health-group-object-id>", role_value = "rag.department.health" },
  { principal_object_id = "<hr-group-object-id>", role_value = "rag.department.hr" },
  { principal_object_id = "<finance-group-object-id>", role_value = "rag.department.finance" },
  { principal_object_id = "<all-employees-group-object-id>", role_value = "rag.employee" }
]
```

3. Run:

```bash
az login --tenant <entra-tenant-id>
az account set --subscription <azure-subscription-id>
cd infra/terraform
terraform init -upgrade
terraform validate
terraform plan
terraform apply
```

4. Capture the outputs:

- `entra_tenant_id`
- `entra_api_client_id` and `entra_api_audience`
- `entra_api_issuer` and `entra_api_jwks_url`
- `entra_api_scope`
- `entra_frontend_client_id`

The Terraform provider lock file will be updated by `terraform init -upgrade`. Review and commit the resulting `.terraform.lock.hcl` change. Do not commit `terraform.tfvars`, state, plan files or credentials.

## Option B: ARM template

The ARM template includes an **optional** Azure CLI deployment script. It is disabled by default so existing Azure resource deployments are not changed. To enable it:

1. Create a user-assigned managed identity in the target tenant.
2. Grant that identity Microsoft Graph **Application.ReadWrite.All** and **AppRoleAssignment.ReadWrite.All** application permissions and grant tenant admin consent. These are privileged directory permissions; use a dedicated identity and remove the permissions after provisioning if they are no longer needed.
3. Deploy the template with:
   - `deployEntraApplications=true`
   - `entraProvisioningIdentityResourceId=<user-assigned-identity-resource-id>`
   - `entraTenantId=<tenant-id>`
   - the existing exported Azure resource name parameters required by the ARM template
   - `entraRoleAssignments` containing group or user object IDs and role values.

Example `entraRoleAssignments` value:

```json
[
  { "principalObjectId": "<rag-admin-group-object-id>", "roleValue": "rag.admin" },
  { "principalObjectId": "<hr-group-object-id>", "roleValue": "rag.department.hr" },
  { "principalObjectId": "<all-employees-group-object-id>", "roleValue": "rag.employee" }
]
```

Supported values are `rag.admin`, `rag.employee`, `rag.department.it`, `rag.department.health`, `rag.department.hr` and `rag.department.finance`. The deployment script creates the two app registrations, API scope, app roles, service principals and requested assignments. It returns client IDs, issuer, JWKS URL, API audience, API scope and role IDs as deployment outputs.

The script uses a user-assigned identity; it does not embed credentials. Azure deployment scripts create temporary supporting resources. Cleanup is configured on success with a one-day retention window for failed runs. Review the deployment output and delete any failed-run resources if the script did not complete.

## Application environment

Set these values in the backend and Streamlit process environments. Keep the same tenant, API audience, issuer and JWKS values across the API and frontend.

```env
AUTH_MODE=jwt
AUTH_JWKS_URL=https://login.microsoftonline.com/<tenant-id>/discovery/v2.0/keys
AUTH_ISSUER=https://login.microsoftonline.com/<tenant-id>/v2.0
AUTH_AUDIENCE=<api-app-client-id>

ENTRA_TENANT_ID=<tenant-id>
ENTRA_CLIENT_ID=<streamlit-public-client-app-id>
ENTRA_API_CLIENT_ID=<api-app-client-id>
ENTRA_API_SCOPE=<api-app-id-uri>/access_as_user
ENTRA_REDIRECT_URI=http://localhost:8501/oauth2callback
```

For Terraform, use the `entra_api_scope` output as `ENTRA_API_SCOPE`. For the ARM option, use the `entraApiScope` output. The API audience is the API app's client ID, not the frontend client ID. The frontend's `ENTRA_CLIENT_ID` is the Streamlit public client registration.

For local development, register the exact redirect URI used by the Streamlit process. For a hosted environment, add its HTTPS callback URI to `entra_redirect_uris` / `entraRedirectUri` and set `ENTRA_REDIRECT_URI` to the same value.

## Validation checklist

- Sign in as an administrator: upload page and department selector are visible; upload to each department succeeds.
- Sign in as an HR user: upload page is visible, no department selector is shown, and a forged Finance upload request returns HTTP 403.
- Sign in as an employee: upload and Knowledge Base pages are absent; chat sends `department=All` and the API forces all configured departments into the search scope.
- Modify a request's department manually: the API still rejects cross-department upload and chat requests for department users.
- Verify tokens have the expected tenant issuer, API audience and `access_as_user` scope.

CI validates role mapping, authorization rules, frontend bearer-header selection, and ARM/ Terraform template structure. A real tenant sign-in, group assignment and browser E2E test still requires tenant credentials and deployment permissions.
