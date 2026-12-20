import pandas as pd
import streamlit as st

from streamlit_app.api_client import APIError, BackendAPIClient


def render_overview_page(client: BackendAPIClient) -> None:
    """Render organization/hotel KPI cards, hotel comparison table, and daily lead chart."""
    st.header("Executive Lead Intelligence Overview")

    try:
        hotels_resp = client.list_hotels(page_size=100)
        hotels = hotels_resp.get("results", [])
    except APIError as exc:
        st.error(f"Could not load hotels: {exc.message}")
        return

    hotel_options = {"All Hotels": None} | {
        f"{h['name']} ({h['city']})": h["id"] for h in hotels
    }
    selected_label = st.selectbox("Filter by Hotel", options=list(hotel_options.keys()))
    selected_hotel_id = hotel_options[selected_label]

    try:
        summary = client.get_reports_summary(hotel=selected_hotel_id)
        hotel_rows = client.get_hotel_wise_report()
        daily_rows = client.get_daily_report(hotel=selected_hotel_id, days=30)
    except APIError as exc:
        st.error(f"Failed to load overview metrics: {exc.message}")
        return

    r1 = st.columns(5)
    r1[0].metric("Ads Discovered", summary["total_advertisements_discovered"])
    r1[1].metric("Relevant Ads", summary["relevant_advertisements"])
    r1[2].metric("Qualified Leads", summary["qualified_leads"])
    r1[3].metric("High-Priority Leads", summary["high_priority_leads"])
    r1[4].metric("Confirmed Bookings", summary["confirmed_bookings"])

    r2 = st.columns(5)
    r2[0].metric("Leads w/ Phone", summary["leads_with_phone"])
    r2[1].metric("Leads w/ Email", summary["leads_with_email"])
    r2[2].metric("Potential Overnight", summary["potential_overnight_stays"])
    r2[3].metric("Confirmed Overnight", summary["confirmed_overnight_stays"])
    r2[4].metric("Conversion Rate", f"{summary['lead_conversion_rate']}%")

    st.divider()
    c_left, c_right = st.columns(2)
    with c_left:
        st.subheader("Hotel-Wise Performance")
        if hotel_rows:
            df_hotels = pd.DataFrame(hotel_rows)[
                [
                    "hotel_name",
                    "city",
                    "total_advertisements_discovered",
                    "qualified_leads",
                    "high_priority_leads",
                    "confirmed_overnight_stays",
                    "confirmed_bookings",
                    "lead_conversion_rate",
                ]
            ]
            st.dataframe(df_hotels, use_container_width=True, hide_index=True)
        else:
            st.info("No active hotels registered yet.")

    with c_right:
        st.subheader("Daily Discovery & Lead Trend")
        if daily_rows:
            df_daily = pd.DataFrame(daily_rows).sort_values("date")
            st.bar_chart(
                df_daily.set_index("date")[
                    ["ads_discovered", "qualified_leads", "high_priority_leads"]
                ]
            )
        else:
            st.info("Run a search job to populate daily discovery trends.")
