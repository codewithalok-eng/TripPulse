import pandas as pd
import streamlit as st

from streamlit_app.api_client import APIError, BackendAPIClient


def render_crm_performance_page(client: BackendAPIClient) -> None:
    """Display per-executive lead assignment, outreach, conversion rate, and booking value."""
    st.header("Sales Team CRM Performance")
    try:
        rows = client.get_crm_performance()
    except APIError as exc:
        st.error(f"Could not load CRM performance: {exc.message}")
        return

    if not rows:
        st.info("No active team members found.")
        return

    st.dataframe(
        pd.DataFrame(rows)[
            [
                "full_name",
                "email",
                "role_code",
                "assigned_leads",
                "contact_attempts",
                "notes_logged",
                "confirmed_bookings",
                "confirmed_booking_value",
                "conversion_rate",
            ]
        ],
        use_container_width=True,
        hide_index=True,
    )
