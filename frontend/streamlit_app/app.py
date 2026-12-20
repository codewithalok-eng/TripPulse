import sys
from pathlib import Path

_FRONTEND_ROOT = str(Path(__file__).resolve().parent.parent)
if _FRONTEND_ROOT not in sys.path:
    sys.path.insert(0, _FRONTEND_ROOT)

import streamlit as st  # noqa: E402

from streamlit_app.api_client import APIError, BackendAPIClient  # noqa: E402
from streamlit_app.views.billing import render_billing_page  # noqa: E402
from streamlit_app.views.crm_performance import render_crm_performance_page  # noqa: E402
from streamlit_app.views.hotels import render_hotels_page  # noqa: E402
from streamlit_app.views.leads import render_leads_page  # noqa: E402
from streamlit_app.views.overview import render_overview_page  # noqa: E402
from streamlit_app.views.searches import render_searches_page  # noqa: E402
from streamlit_app.views.super_admin import render_super_admin_page  # noqa: E402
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
                    st.session_state["tour_active"] = True
                    st.session_state["tour_step_idx"] = 0
                    st.rerun()
                except APIError as exc:
                    st.error(f"{exc.code}: {exc.message}")
        st.caption(
            "Local Demo Accounts (after `manage.py seed_demo_data`): "
            "Hotel Nexus Owner `owner@nexushospitality.demo` | "
            "Super Admin `admin@trippulse.demo` (password: `DemoPass!2026`)"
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

        if memberships:
            org_choices = {
                f"{m['organization']['name']} ({m['role']['code']})": m["organization"]["id"]
                for m in memberships
            }
            selected_org_label = st.selectbox("Organization", options=list(org_choices.keys()))
            st.session_state["organization_id"] = org_choices[selected_org_label]
            client.organization_id = st.session_state["organization_id"]
        else:
            st.warning("No organization found. Create one below:")
            with st.form("sidebar_create_org"):
                org_name = st.text_input("Organization Name", placeholder="Nexus Hospitality")
                if st.form_submit_button("Create Organization"):
                    try:
                        org = client.create_organization(name=org_name)
                        st.session_state["organization_id"] = org["id"]
                        st.rerun()
                    except APIError as exc:
                        st.error(exc.message)

        nav_items = [
            "Overview",
            "Qualified Leads",
            "CRM Performance",
            "Search Discovery",
            "Hotels & Config",
            "Billing & Plan",
            "Website Tour",
        ]
        if user.get("is_super_admin"):
            nav_items.append("Super Admin")

        st.button(
            "Start Website Tour",
            use_container_width=True,
            on_click=start_website_tour,
            kwargs={"navigate_to_step_page": True},
        )

        current_nav = st.session_state.get("nav_page", "Overview")
        if current_nav not in nav_items:
            current_nav = "Overview"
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
        render_leads_page(client)
    elif nav == "CRM Performance":
        render_crm_performance_page(client)
    elif nav == "Search Discovery":
        render_searches_page(client)
    elif nav == "Hotels & Config":
        render_hotels_page(client)
    elif nav == "Billing & Plan":
        render_billing_page(client)


if __name__ == "__main__":
    main()
