import pandas as pd
import streamlit as st

from streamlit_app.api_client import APIError, BackendAPIClient


def render_super_admin_page(client: BackendAPIClient) -> None:
    """Render the platform-wide Super Admin console (Orgs, Hotels, Plans, Sources, Failed Jobs, Audit)."""
    st.header("SaaS Platform Super Admin Console")

    try:
        overview = client.get_super_admin_overview()
        orgs = client.list_super_admin_organizations()
        hotels = client.list_super_admin_hotels()
        plans = client.list_super_admin_plans()
        sources = client.list_super_admin_sources()
        failed = client.get_super_admin_failed_jobs()
        audit_data = client.list_audit_logs(page_size=25)
    except APIError as exc:
        st.error(f"Super Admin access error: {exc.message}")
        return

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Organizations", overview["organizations"]["total"])
    c2.metric("Active Hotels", overview["active_hotels"])
    c3.metric("AI Cost (USD)", f"${overview['ai_consumption']['estimated_cost_usd']}")
    c4.metric("Paid Revenue (INR)", f"INR {overview['billing']['paid_revenue_inr']}")

    tab_orgs, tab_hotels, tab_plans, tab_sources, tab_failed, tab_audit = st.tabs(
        ["Organizations", "All Hotels", "Plans", "Sources", "Failed Jobs", "Audit Logs"]
    )

    with tab_orgs:
        st.subheader("Subscribed Tenant Organizations")
        if orgs:
            st.dataframe(pd.DataFrame(orgs), use_container_width=True, hide_index=True)
            org_options = {f"{o['name']} ({o['status']})": o["id"] for o in orgs}
            with st.form("super_admin_org_status_form"):
                sc1, sc2 = st.columns([3, 1])
                sel_org = sc1.selectbox("Select Organization", options=list(org_options.keys()))
                new_status = sc2.selectbox("Set Status", options=["ACTIVE", "SUSPENDED", "INACTIVE"])
                if st.form_submit_button("Update Organization Status"):
                    try:
                        client.update_super_admin_org_status(org_options[sel_org], new_status)
                        st.success(f"Updated organization status to {new_status}.")
                        st.rerun()
                    except APIError as exc:
                        st.error(exc.message)
        else:
            st.info("No organizations registered yet.")

    with tab_hotels:
        st.subheader("All Registered Hotels Across Platform")
        if hotels:
            st.dataframe(pd.DataFrame(hotels), use_container_width=True, hide_index=True)
        else:
            st.info("No hotels registered yet.")

    with tab_plans:
        st.subheader("Subscription Plans")
        if plans:
            st.dataframe(pd.DataFrame(plans), use_container_width=True, hide_index=True)
            plan_map = {f"{p['name']} ({p['code']})": p for p in plans}
            with st.form("super_admin_plan_form"):
                sel_plan_label = st.selectbox("Select Plan to Update", options=list(plan_map.keys()))
                sel_plan = plan_map[sel_plan_label]
                p1, p2, p3 = st.columns(3)
                max_hotels = p1.number_input("Max Hotels", min_value=1, value=int(sel_plan["max_hotels"]))
                search_lim = p2.number_input(
                    "Monthly Search Limit",
                    min_value=1,
                    value=int(sel_plan["monthly_search_limit"]),
                )
                price_inr = p3.text_input("Monthly Price (INR)", value=str(sel_plan["monthly_price_inr"]))
                if st.form_submit_button("Save Plan Limits"):
                    try:
                        client.update_super_admin_plan(
                            sel_plan["id"],
                            max_hotels=int(max_hotels),
                            monthly_search_limit=int(search_lim),
                            monthly_price_inr=price_inr,
                        )
                        st.success("Subscription plan updated.")
                        st.rerun()
                    except APIError as exc:
                        st.error(exc.message)

    with tab_sources:
        st.subheader("Authorized Web & Social Discovery Sources")
        if sources:
            st.dataframe(pd.DataFrame(sources), use_container_width=True, hide_index=True)
            src_map = {f"{s['name']} [{s['code']}]": s for s in sources}
            with st.form("super_admin_source_form"):
                sel_src_label = st.selectbox("Select Source", options=list(src_map.keys()))
                sel_src = src_map[sel_src_label]
                is_active = st.checkbox("Is Active", value=bool(sel_src["is_active"]))
                respects_robots = st.checkbox(
                    "Respects robots.txt",
                    value=bool(sel_src["respects_robots_txt"]),
                )
                if st.form_submit_button("Update Source Configuration"):
                    try:
                        client.update_super_admin_source(
                            sel_src["id"],
                            is_active=is_active,
                            respects_robots_txt=respects_robots,
                        )
                        st.success("Discovery source configuration updated.")
                        st.rerun()
                    except APIError as exc:
                        st.error(exc.message)

    with tab_failed:
        st.subheader("Failed Operational Jobs")
        st.json(failed)

    with tab_audit:
        st.subheader("Global Audit Logs")
        rows = audit_data.get("results", []) if isinstance(audit_data, dict) else []
        if rows:
            st.dataframe(pd.DataFrame(rows), use_container_width=True, hide_index=True)
        else:
            st.info("No audit entries recorded yet.")
