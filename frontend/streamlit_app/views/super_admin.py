import pandas as pd
import streamlit as st

from streamlit_app.api_client import APIError, BackendAPIClient


def render_super_admin_page(client: BackendAPIClient) -> None:
    st.header("SaaS Platform Super Admin Console")

    try:
        overview = client.get_super_admin_overview()
        orgs = client.list_super_admin_organizations()
        failed = client.get_super_admin_failed_jobs()
    except APIError as exc:
        st.error(f"Super Admin access error: {exc.message}")
        return

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Organizations", overview["organizations"]["total"])
    c2.metric("Active Hotels", overview["active_hotels"])
    c3.metric("AI Cost (USD)", f"${overview['ai_consumption']['estimated_cost_usd']}")
    c4.metric("Paid Revenue (INR)", f"INR {overview['billing']['paid_revenue_inr']}")

    st.subheader("Tenant Organizations")
    if orgs:
        st.dataframe(pd.DataFrame(orgs), use_container_width=True, hide_index=True)

    st.subheader("Failed Operational Jobs")
    st.json(failed)
