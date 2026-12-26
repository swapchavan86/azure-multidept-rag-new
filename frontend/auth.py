"""Microsoft Entra sign-in and server-side access-token acquisition for Streamlit."""
import os

import msal
import requests
import streamlit as st


def _api_base() -> str:
    return os.getenv("RAG_API_URL", "http://127.0.0.1:8000").rstrip("/")


def api_access_token() -> str:
    return str(st.session_state.get("entra_access_token", "")).strip()


def _local_identity() -> dict:
    roles = [item.strip().casefold() for item in os.getenv("LOCAL_DEMO_ROLES", "rag.admin").split(",") if item.strip()]
    departments = [item.strip() for item in os.getenv("LOCAL_DEMO_DEPARTMENTS", "IT,Health,HR,Finance").split(",") if item.strip()]
    return {
        "subject": os.getenv("LOCAL_DEMO_SUBJECT", "local-demo-user"),
        "roles": roles,
        "departments": departments,
        "is_admin": "rag.admin" in roles,
        "is_employee": "rag.employee" in roles,
    }


def _entra_client():
    tenant_id = os.getenv("ENTRA_TENANT_ID", "").strip()
    client_id = os.getenv("ENTRA_CLIENT_ID", "").strip()
    if not tenant_id or not client_id:
        st.error("Microsoft Entra is not configured. Set ENTRA_TENANT_ID and ENTRA_CLIENT_ID.")
        st.stop()
    return msal.PublicClientApplication(
        client_id=client_id,
        authority=f"https://login.microsoftonline.com/{tenant_id}",
    )


def _identity_from_api(access_token: str) -> dict | None:
    try:
        response = requests.get(
            f"{_api_base()}/api/me",
            headers={"Authorization": f"Bearer {access_token}"},
            timeout=15,
        )
        response.raise_for_status()
        return response.json()
    except requests.RequestException as exc:
        st.error(f"Unable to validate the signed-in identity with the API: {exc}")
        return None


def require_auth() -> dict:
    """Require an authenticated identity and return API-validated roles/departments."""
    if os.getenv("AUTH_MODE", "local").casefold() == "local":
        identity = _local_identity()
    else:
        access_token = api_access_token()
        if access_token:
            identity = st.session_state.get("entra_identity")
            if not identity:
                identity = _identity_from_api(access_token)
                if identity:
                    st.session_state.entra_identity = identity
            if identity:
                return identity
            st.session_state.pop("entra_access_token", None)
            st.session_state.pop("entra_identity", None)

        client = _entra_client()
        api_client_id = os.getenv("ENTRA_API_CLIENT_ID", "").strip()
        redirect_uri = os.getenv("ENTRA_REDIRECT_URI", "http://localhost:8501/oauth2callback").strip()
        if not api_client_id:
            st.error("Set ENTRA_API_CLIENT_ID to the backend API app registration client ID.")
            st.stop()
        api_scope = os.getenv("ENTRA_API_SCOPE", f"api://{api_client_id}/access_as_user").strip()
        scopes = [api_scope]

        if st.query_params.get("code"):
            flow = st.session_state.pop("entra_auth_flow", None)
            if not flow:
                st.error("The sign-in session expired. Start sign-in again.")
                st.query_params.clear()
                st.stop()
            try:
                result = client.acquire_token_by_auth_code_flow(flow, dict(st.query_params))
            except (ValueError, KeyError) as exc:
                st.error(f"Microsoft Entra sign-in could not be completed: {exc}")
                st.query_params.clear()
                st.stop()
            token = result.get("access_token")
            if not token:
                st.error(result.get("error_description", "Microsoft Entra did not issue an API access token."))
                st.query_params.clear()
                st.stop()
            st.session_state.entra_access_token = token
            st.query_params.clear()
            identity = _identity_from_api(token)
            if not identity:
                st.session_state.pop("entra_access_token", None)
                st.stop()
            st.session_state.entra_identity = identity
            st.rerun()

        flow = client.initiate_auth_code_flow(
            scopes=scopes,
            redirect_uri=redirect_uri,
        )
        if "auth_uri" not in flow:
            st.error(flow.get("error_description", "Unable to start Microsoft Entra sign-in."))
            st.stop()
        st.session_state.entra_auth_flow = flow
        st.title("Sign in")
        st.write("Authenticate with your organization's Microsoft Entra account.")
        st.link_button("Sign in with Microsoft", flow["auth_uri"], type="primary")
        st.stop()

    if st.sidebar.button("Sign out", key="local_sign_out"):
        st.session_state.clear()
        st.rerun()
    return identity
