import sys
from pathlib import Path

# Ensure `frontend/` is on sys.path so `streamlit run frontend/streamlit_app/app.py`
# resolves `streamlit_app.*` imports even when PYTHONPATH is unset.
_FRONTEND_ROOT = str(Path(__file__).resolve().parent.parent)
if _FRONTEND_ROOT not in sys.path:
    sys.path.insert(0, _FRONTEND_ROOT)

import streamlit as st  # noqa: E402

from streamlit_app.api_client import APIError, BackendAPIClient  # noqa: E402
from streamlit_app.rbac import resolve_role_context  # noqa: E402
from streamlit_app.views.billing import render_billing_page  # noqa: E402
from streamlit_app.views.crm_performance import render_crm_performance_page  # noqa: E402
from streamlit_app.views.hotels import render_hotels_page  # noqa: E402
from streamlit_app.views.leads import render_leads_page  # noqa: E402
from streamlit_app.views.overview import render_overview_page  # noqa: E402
from streamlit_app.views.searches import render_searches_page  # noqa: E402
from streamlit_app.views.super_admin import render_super_admin_page  # noqa: E402
from streamlit_app.views.team import render_team_page  # noqa: E402
from streamlit_app.views.tour import (  # noqa: E402
    render_guided_tour_banner,
    render_tour_page,
    start_website_tour,
)

st.set_page_config(
    page_title="TripPulse — Hotel Lead Intelligence SaaS",
    layout="wide",
    initial_sidebar_state="expanded",
)


def _get_client() -> BackendAPIClient:
    return BackendAPIClient(
        access_token=st.session_state.get("access_token"),
        refresh_token=st.session_state.get("refresh_token"),
        organization_id=st.session_state.get("organization_id"),
    )


def _sync_client_tokens(client: BackendAPIClient) -> None:
    st.session_state["access_token"] = client.access_token
    st.session_state["refresh_token"] = client.refresh_token
    st.session_state["organization_id"] = client.organization_id


def _render_auth_screen(client: BackendAPIClient) -> None:
    """Render public Sign In, Registration, Email Verification, and Website Tour tabs."""
    st.title("TripPulse — AI Hotel Lead Intelligence & Business Development SaaS")
    st.caption("AI-powered group travel lead discovery for independent hotels & hospitality chains")

    tab_login, tab_register, tab_verify, tab_tour = st.tabs(
        ["Sign In", "Create Account", "Verify Email", "Website Tour (How It Works)"]
    )

    with tab_login:
        with st.form("login_form"):
            email = st.text_input("Work Email")
            password = st.text_input("Password", type="password")
            if st.form_submit_button("Sign In", type="primary"):
                try:
                    data = client.login(email=email, password=password)
                    _sync_client_tokens(client)
                    st.session_state["user"] = data["user"]
                    st.session_state.pop("nav_page", None)
                    st.session_state.pop("main_nav_radio", None)
                    st.session_state["tour_active"] = not bool(
                        data["user"].get("is_super_admin")
                    )
                    st.session_state["tour_step_idx"] = 0
                    st.rerun()
                except APIError as exc:
                    st.error(f"{exc.code}: {exc.message}")
        with st.expander("Role-Wise Demo Accounts (Local Testing | Password: DemoPass!2026)"):
            st.markdown(
                "- **SaaS Super Admin** (`is_super_admin`): `admin@trippulse.demo` — Platform console, all orgs & all hotels\n"
                "- **Organization Owner** (`ORG_OWNER`): `owner@nexushospitality.demo` — Hotel Nexus (Lucknow) & Hotel Nexus Kashi\n"
                "- **Hotel Sales Executive** (`HOTEL_SALES_EXEC`): `sales@nexushospitality.demo` — Focused outbound sales desk\n"
                "- **Second Tenant Org Owner** (`ORG_OWNER`): `owner@awadhstays.demo` — Awadh Palace Inn (Ayodhya)"
            )

    with tab_register, st.form("register_form"):
        full_name = st.text_input("Full Name")
        reg_email = st.text_input("Email")
        reg_pass = st.text_input("Password (min 10 chars)", type="password")
        if st.form_submit_button("Register"):
            try:
                client.register(email=reg_email, password=reg_pass, full_name=full_name)
                st.success("Account registered. Check your verification email and verify on the next tab.")
            except APIError as exc:
                st.error(exc.message)

    with tab_verify, st.form("verify_form"):
        token = st.text_input("Verification Token")
        if st.form_submit_button("Verify Email"):
            try:
                client.verify_email(token=token)
                st.success("Email verified! You can now sign in.")
            except APIError as exc:
                st.error(exc.message)

    with tab_tour:
        render_tour_page(is_authenticated=False)


def main() -> None:
    """Authenticate the session, resolve RBAC role context, and route to the active screen."""
    client = _get_client()

    if not st.session_state.get("access_token"):
        _render_auth_screen(client)
        return

    with st.sidebar:
        user = st.session_state.get("user", {})
        st.markdown(f"### {user.get('full_name') or user.get('email', 'Account')}")
        st.caption(user.get("email", ""))

        try:
            memberships = client.list_my_organizations()
            _sync_client_tokens(client)
        except APIError as exc:
            st.error(f"Session error: {exc.message}")
            if st.button("Reset Session"):
                st.session_state.clear()
                st.rerun()
            return

        active_membership: dict | None = None
        if memberships:
            org_choices = {
                f"{m['organization']['name']} ({m['role']['code']})": m for m in memberships
            }
            selected_org_label = st.selectbox("Organization", options=list(org_choices.keys()))
            active_membership = org_choices[selected_org_label]
            st.session_state["organization_id"] = active_membership["organization"]["id"]
            client.organization_id = st.session_state["organization_id"]
        elif not user.get("is_super_admin"):
            st.warning("No organization found. Create one or accept an invite:")
            with st.form("sidebar_create_org"):
                org_name = st.text_input("Organization Name", placeholder="Nexus Hospitality")
                if st.form_submit_button("Create Organization"):
                    try:
                        org = client.create_organization(name=org_name)
                        st.session_state["organization_id"] = org["id"]
                        st.rerun()
                    except APIError as exc:
                        st.error(exc.message)
            with st.form("sidebar_accept_invite"):
                inv_token = st.text_input("Invitation Token")
                if st.form_submit_button("Accept Invitation"):
                    try:
                        membership = client.accept_invitation(token=inv_token)
                        st.session_state["organization_id"] = membership["organization"]
                        st.success("Joined organization!")
                        st.rerun()
                    except APIError as exc:
                        st.error(exc.message)

        role_ctx = resolve_role_context(user=user, active_membership=active_membership)
        st.info(f"**Logged in as:** {role_ctx.role_label} (`{role_ctx.role_code}`)")

        nav_items = list(role_ctx.nav_items)

        if "Overview" in nav_items:
            st.button(
                "Start Website Tour",
                use_container_width=True,
                on_click=start_website_tour,
                kwargs={"navigate_to_step_page": True},
            )

        current_nav = st.session_state.get("nav_page", role_ctx.default_nav)
        if current_nav not in nav_items:
            current_nav = role_ctx.default_nav
        if (
            "main_nav_radio" not in st.session_state
            or st.session_state["main_nav_radio"] not in nav_items
        ):
            st.session_state["main_nav_radio"] = current_nav

        nav = st.radio("Navigation", nav_items, key="main_nav_radio")
        st.session_state["nav_page"] = nav

        st.divider()
        if st.button("Sign Out"):
            client.logout()
            st.session_state.clear()
            st.rerun()

    # Main screen role banner so the active role and permissions scope are always clear
    org_suffix = (
        f" — Organization: **{active_membership['organization']['name']}**"
        if active_membership
        else ""
    )
    st.caption(
        f"**Logged in as:** `{role_ctx.role_label}` (`{role_ctx.role_code}`){org_suffix} | "
        f"Scope: {role_ctx.scope_summary}"
    )

    if nav == "Website Tour":
        render_tour_page(is_authenticated=True)
        return

    render_guided_tour_banner()

    if nav == "Super Admin":
        render_super_admin_page(client)
        return

    if not st.session_state.get("organization_id"):
        st.info("Create or join an organization in the sidebar to begin.")
        return

    if nav == "Overview":
        render_overview_page(client)
    elif nav == "Qualified Leads":
        render_leads_page(
            client,
            permissions=role_ctx.permissions,
            organization_id=st.session_state.get("organization_id"),
        )
    elif nav == "CRM Performance":
        render_crm_performance_page(client)
    elif nav == "Search Discovery":
        render_searches_page(client)
    elif nav == "Hotels & Config":
        render_hotels_page(client)
    elif nav == "Billing & Plan":
        render_billing_page(client)
    elif nav == "Team & Invites":
        render_team_page(
            client,
            organization_id=str(st.session_state["organization_id"]),
            actor_role_code=role_ctx.role_code,
        )


if __name__ == "__main__":
    main()
