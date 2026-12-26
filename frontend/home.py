import streamlit as st

from frontend.auth import require_auth

identity = require_auth()
st.markdown(
    """
    <div style="padding:2rem;border-radius:18px;color:white;background:linear-gradient(120deg,#14284b,#2457a6 65%,#3979c9)">
      <div style="font-size:.75rem;letter-spacing:.1em;text-transform:uppercase;color:#c6d9ff">Enterprise AI Platform</div>
      <h1 style="color:white;margin:.4rem 0">Multi-Department Knowledge Assistant</h1>
      <p style="color:#e0eaff">Search organizational knowledge with department-aware access control and grounded answers.</p>
    </div>
    """,
    unsafe_allow_html=True,
)
st.write("")
st.subheader("Signed-in access")
if identity.get("is_admin"):
    st.success("Administrator · Upload and search across all departments")
elif identity.get("is_employee"):
    st.info("Employee · Chat access across all configured departments")
else:
    st.info("Department member · Upload and search within assigned department(s)")
st.caption("Assigned departments: " + (", ".join(identity.get("departments", [])) or "All departments (employee/admin policy)"))
left, right = st.columns(2)
with left:
    st.markdown("**Document ingestion**")
    st.write("Authorized administrators and department members can upload and manage indexed content.")
with right:
    st.markdown("**Enterprise chat**")
    st.write("Answers are retrieved only from the departments permitted by the signed-in Entra role.")
