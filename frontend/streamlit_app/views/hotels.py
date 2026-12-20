from datetime import date

import streamlit as st

from streamlit_app.api_client import APIError, BackendAPIClient


def render_hotels_page(client: BackendAPIClient) -> None:
    """Manage hotel profiles, geocoded coordinates, search date/size configs, and keywords."""
    st.header("Hotel Profiles & Search Preferences")

    tab_list, tab_create = st.tabs(["Configured Hotels", "Register New Hotel"])

    with tab_list:
        try:
            hotels = client.list_hotels(page_size=100).get("results", [])
        except APIError as exc:
            st.error(f"Could not load hotels: {exc.message}")
            hotels = []

        if not hotels:
            st.info("No hotels found in this organization. Register your first hotel in the next tab.")
        else:
            for hotel in hotels:
                status_label = "Active" if hotel["is_active"] else "Inactive"
                with st.expander(f"{hotel['name']} — {hotel['city']}, {hotel['state']} ({status_label})"):
                    c1, c2 = st.columns(2)
                    c1.write(f"**Address:** {hotel['address_line']}")
                    c1.write(f"**Landmark:** {hotel.get('nearby_landmark') or '—'}")
                    c1.write(f"**Phone:** {hotel.get('business_phone') or '—'}")
                    c2.write(f"**Rooms:** {hotel['total_rooms']} | **Max Group:** {hotel['max_group_capacity']}")
                    c2.write(
                        f"**Coordinates:** {hotel.get('latitude')}, {hotel.get('longitude')} "
                        f"(Verified: {hotel.get('location_verified')})"
                    )

                    cfg = hotel.get("search_configuration") or {}
                    st.subheader("Search Configuration")
                    with st.form(f"cfg_form_{hotel['id']}"):
                        d1, d2 = st.columns(2)
                        start_val = (
                            date.fromisoformat(cfg["target_start_date"])
                            if cfg.get("target_start_date")
                            else date(2026, 12, 20)
                        )
                        end_val = (
                            date.fromisoformat(cfg["target_end_date"])
                            if cfg.get("target_end_date")
                            else date(2026, 12, 30)
                        )
                        t_start = d1.date_input("Target Start Date", value=start_val)
                        t_end = d2.date_input("Target End Date", value=end_val)
                        g1, g2 = st.columns(2)
                        min_g = g1.number_input("Min Group Size", min_value=1, value=int(cfg.get("min_group_size", 5)))
                        max_g = g2.number_input("Max Group Size", min_value=1, value=int(cfg.get("max_group_size", 40)))
                        nearby_str = st.text_input(
                            "Nearby Cities (comma-separated)",
                            value=", ".join(cfg.get("nearby_cities", [])),
                        )
                        cats_str = st.text_input(
                            "Travel Categories (comma-separated)",
                            value=", ".join(cfg.get("travel_categories", [])),
                        )
                        cron_expr = st.text_input("Schedule Cron", value=cfg.get("schedule_cron", "0 6 * * *"))
                        auto_enabled = st.checkbox(
                            "Enable Scheduled Searches",
                            value=bool(cfg.get("is_auto_search_enabled", True)),
                        )
                        if st.form_submit_button("Save Search Configuration"):
                            try:
                                client.upsert_search_config(
                                    hotel["id"],
                                    {
                                        "target_start_date": t_start.isoformat(),
                                        "target_end_date": t_end.isoformat(),
                                        "min_group_size": int(min_g),
                                        "max_group_size": int(max_g),
                                        "nearby_cities": [x.strip() for x in nearby_str.split(",") if x.strip()],
                                        "travel_categories": [x.strip() for x in cats_str.split(",") if x.strip()],
                                        "schedule_cron": cron_expr,
                                        "is_auto_search_enabled": auto_enabled,
                                    },
                                )
                                st.success("Search configuration saved.")
                                st.rerun()
                            except APIError as exc:
                                st.error(exc.message)

                    st.subheader("Discovery Keywords")
                    kws = hotel.get("keywords", [])
                    if kws:
                        st.write(", ".join(f"`{k['keyword']}`" for k in kws))
                    with st.form(f"kw_form_{hotel['id']}"):
                        kc1, kc2 = st.columns([3, 1])
                        new_kw = kc1.text_input("Add Keyword")
                        kw_cat = kc2.selectbox(
                            "Category",
                            ["CITY", "CORRIDOR", "TOUR_PACKAGE", "LANDMARK", "GROUP_TYPE", "CUSTOM"],
                        )
                        if st.form_submit_button("Add Keyword"):
                            try:
                                client.add_hotel_keyword(hotel["id"], keyword=new_kw, category=kw_cat)
                                st.success(f"Added keyword '{new_kw}'.")
                                st.rerun()
                            except APIError as exc:
                                st.error(exc.message)

    with tab_create:
        st.subheader("Address Geocoding Lookup")
        geo_query = st.text_input(
            "Search Address / Landmark",
            placeholder="e.g., Near Charbagh Railway Station, Lucknow, Uttar Pradesh",
        )
        if st.button("Lookup Coordinates"):
            try:
                geo = client.geocode_address(address_query=geo_query)
                if geo.get("found"):
                    st.session_state["geocoded_hotel"] = geo
                    st.success(f"Verified coordinates: {geo['latitude']}, {geo['longitude']} ({geo['formatted_address']})")
                else:
                    st.warning("Address not found by geocoding provider; coordinates will not be fabricated.")
            except APIError as exc:
                st.error(exc.message)

        geo_data = st.session_state.get("geocoded_hotel", {})
        with st.form("register_hotel_form"):
            name = st.text_input("Hotel Name", placeholder="Hotel Nexus")
            category = st.selectbox(
                "Category",
                ["BUSINESS", "LUXURY", "BOUTIQUE", "RESORT", "HERITAGE", "BUDGET", "OTHER"],
            )
            address_line = st.text_input("Street Address", value=geo_data.get("formatted_address") or "")
            c1, c2, c3 = st.columns(3)
            city = c1.text_input("City", value=geo_data.get("city") or "")
            state = c2.text_input("State", value=geo_data.get("state") or "")
            pin_code = c3.text_input("PIN Code", value=geo_data.get("pin_code") or "")
            landmark = st.text_input("Nearby Landmark", placeholder="Near Charbagh Railway Station")
            p1, p2 = st.columns(2)
            phone = p1.text_input("Business Phone", placeholder="+915224001234")
            email = p2.text_input("Contact Email")
            r1, r2 = st.columns(2)
            total_rooms = r1.number_input("Total Rooms", min_value=1, value=45)
            max_cap = r2.number_input("Max Group Capacity", min_value=1, value=40)

            if st.form_submit_button("Register Hotel"):
                payload = {
                    "name": name,
                    "category": category,
                    "address_line": address_line,
                    "city": city,
                    "state": state,
                    "country": "India",
                    "pin_code": pin_code,
                    "latitude": geo_data.get("latitude"),
                    "longitude": geo_data.get("longitude"),
                    "nearby_landmark": landmark,
                    "business_phone": phone,
                    "contact_email": email,
                    "total_rooms": int(total_rooms),
                    "max_group_capacity": int(max_cap),
                }
                try:
                    created = client.create_hotel(payload)
                    st.session_state.pop("geocoded_hotel", None)
                    st.success(f"Registered {created['name']} ({created['city']}).")
                    st.rerun()
                except APIError as exc:
                    st.error(exc.message)
