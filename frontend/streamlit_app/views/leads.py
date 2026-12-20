import pandas as pd
import streamlit as st

from streamlit_app.api_client import APIError, BackendAPIClient


def _format_contacts(contacts: list[dict]) -> str:
    parts: list[str] = []
    for c in contacts:
        label = c.get("company_name") or c.get("contact_person") or "Operator"
        methods = [
            f"{m['method_type']}: {m['normalized_value']}"
            for m in c.get("methods", [])
            if m.get("is_valid")
        ]
        parts.append(f"{label} ({', '.join(methods)})" if methods else label)
    return " | ".join(parts) if parts else "No public contact details"


def render_leads_page(
    client: BackendAPIClient,
    *,
    permissions: frozenset[str] = frozenset({"leads.view", "crm.manage", "leads.assign", "reports.export"}),
    organization_id: str | None = None,
) -> None:
    """Inspect qualified hotel leads, grounded evidence, contacts, Excel export, and CRM actions."""
    st.header("Qualified Hotel Leads & Evidence Inspector")

    try:
        hotels = client.list_hotels(page_size=100).get("results", [])
    except APIError as exc:
        st.error(f"Could not load hotels: {exc.message}")
        return

    hotel_options = {"All Hotels": None} | {
        f"{h['name']} ({h['city']})": h["id"] for h in hotels
    }

    with st.expander("Lead Filters & Excel Export", expanded=True):
        f1, f2, f3, f4 = st.columns(4)
        selected_hotel_label = f1.selectbox("Hotel", options=list(hotel_options.keys()))
        tier = f2.selectbox(
            "Priority Tier",
            ["", "HIGH_PRIORITY", "QUALIFIED", "POTENTIAL", "LOW_RELEVANCE"],
        )
        overnight = f3.selectbox(
            "Overnight Stay",
            ["", "CONFIRMED_OVERNIGHT", "POSSIBLE_OVERNIGHT", "NO_OVERNIGHT", "UNKNOWN"],
        )
        min_score = f4.slider("Minimum Score", min_value=0, max_value=100, value=0)

        f5, f6, f7, f8 = st.columns(4)
        has_phone = f5.checkbox("Has Valid Phone / WhatsApp")
        has_email = f6.checkbox("Has Valid Email")
        hide_dups = f7.checkbox("Hide Duplicate Ads", value=True)
        can_export = "reports.export" in permissions
        export_clicked = (
            f8.button("Export Filtered Excel (.xlsx)") if can_export else False
        )

    filters = {
        "hotel": hotel_options[selected_hotel_label],
        "priority_tier": tier or None,
        "overnight_classification": overnight or None,
        "min_score": min_score if min_score > 0 else None,
        "has_phone": True if has_phone else None,
        "has_email": True if has_email else None,
        "hide_duplicates": True if hide_dups else None,
    }

    if export_clicked:
        try:
            export_job = client.create_excel_export({k: v for k, v in filters.items() if v is not None})
            export_status = client.get_export_job(export_job["id"])
            if export_status.get("status") == "COMPLETED":
                xlsx_bytes = client.download_excel_export(export_job["id"])
                st.session_state["latest_export_bytes"] = xlsx_bytes
                st.session_state["latest_export_name"] = export_status.get("file_name", "leads.xlsx")
                st.success(f"Exported {export_status.get('row_count', 0)} lead(s).")
            else:
                st.info(f"Export job queued ({export_status.get('status')}).")
        except APIError as exc:
            st.error(f"Export failed: {exc.message}")

    if st.session_state.get("latest_export_bytes"):
        st.download_button(
            label=f"Download {st.session_state.get('latest_export_name', 'leads.xlsx')}",
            data=st.session_state["latest_export_bytes"],
            file_name=st.session_state.get("latest_export_name", "leads.xlsx"),
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )

    try:
        leads_resp = client.list_leads(**filters, page_size=50)
        leads = leads_resp.get("results", [])
    except APIError as exc:
        st.error(f"Failed to load leads: {exc.message}")
        return

    if not leads:
        st.info("No leads matched the selected filters.")
        return

    table_rows = [
        {
            "ID": lead["id"],
            "Hotel": lead["hotel_name"],
            "Package": lead["package_name"],
            "Score": lead["total_score"],
            "Priority": lead["priority_tier"],
            "Route Stop": lead["target_city_stop_type"],
            "Overnight": lead["overnight_classification"],
            "Group Size": lead.get("group_size"),
            "Departure": lead.get("departure_date"),
            "Contacts": _format_contacts(lead.get("contacts", [])),
            "CRM Status": lead["crm_status"],
        }
        for lead in leads
    ]
    st.dataframe(pd.DataFrame(table_rows), use_container_width=True, hide_index=True)

    st.divider()
    st.subheader("Lead Detail & Qualification Explanation")
    lead_labels = {
        f"[{lead['total_score']}] {lead['priority_tier']} — {lead['package_name']} ({lead['hotel_name']})": lead["id"]
        for lead in leads
    }
    chosen_label = st.selectbox("Select Lead to Inspect", options=list(lead_labels.keys()))
    if chosen_label:
        try:
            detail = client.get_lead(lead_labels[chosen_label])
        except APIError as exc:
            st.error(exc.message)
            return

        c1, c2, c3 = st.columns(3)
        c1.metric("Lead Score", f"{detail['total_score']} / 100")
        c2.metric("Priority Tier", detail["priority_tier"])
        c3.metric("Overnight Opportunity", detail["overnight_classification"])

        st.markdown(f"**Original Advertisement URL:** [{detail['source_url']}]({detail['source_url']})")

        left, right = st.columns(2)
        with left:
            st.markdown("**Route, Date & Overnight Evidence**")
            st.write(f"- **Route Classification:** `{detail['target_city_stop_type']}` — {detail['route_evidence']}")
            st.write(f"- **Date Match:** `{detail['date_match_status']}` — {detail['date_evidence']}")
            st.write(f"- **Est. Arrival:** {detail.get('estimated_arrival_date') or 'Not established'}")
            st.write(f"- **Overnight Evidence:** {detail['overnight_evidence']}")

            st.markdown("**Extracted Business Contacts**")
            st.write(_format_contacts(detail.get("contacts", [])))

        with right:
            st.markdown("**Explainable Score Breakdown**")
            reasons = detail.get("score_reasons", [])
            if reasons:
                st.dataframe(
                    pd.DataFrame(reasons)[["component_key", "points_awarded", "max_points", "explanation"]],
                    use_container_width=True,
                    hide_index=True,
                )

        pkg = detail.get("trip_package") or {}
        st.markdown("**Extracted Travel Itinerary**")
        st.write(
            f"Origin: **{pkg.get('origin_city') or 'Unknown'}** | "
            f"Destination: **{pkg.get('destination_city') or 'Unknown'}** | "
            f"Route: `{' -> '.join(pkg.get('advertised_route') or [])}` | "
            f"Group Size: **{pkg.get('group_size') or 'Unknown'}**"
        )
        if pkg.get("itinerary_nights"):
            st.dataframe(pd.DataFrame(pkg["itinerary_nights"]), use_container_width=True, hide_index=True)

        with st.expander("Preserved Raw Advertisement Content"):
            st.text(detail.get("raw_content", ""))

        st.divider()
        st.subheader("CRM Pipeline & Activity History")
        if "leads.assign" in permissions and organization_id:
            try:
                members = client.list_organization_members(organization_id)
                active_members = [m for m in members if m.get("is_active")]
                if active_members:
                    assignee_map = {
                        f"{m.get('user_full_name') or m['user_email']} ({m['role_code']})": m["user"]
                        for m in active_members
                    }
                    with st.form(f"assign_lead_form_{detail['id']}"):
                        ac1, ac2 = st.columns([3, 1])
                        chosen_member = ac1.selectbox(
                            "Assign Lead to Sales Executive / Manager",
                            options=list(assignee_map.keys()),
                        )
                        if ac2.form_submit_button("Assign Lead"):
                            try:
                                client.assign_lead(
                                    detail["id"],
                                    assigned_to_user_id=assignee_map[chosen_member],
                                )
                                st.success("Lead assigned.")
                                st.rerun()
                            except APIError as exc:
                                st.error(exc.message)
            except APIError:
                pass

        crm_col1, crm_col2 = st.columns(2)
        with crm_col1, st.form(f"crm_status_form_{detail['id']}"):
            statuses = [
                "NEW",
                "REVIEWED",
                "CONTACTED",
                "INTERESTED",
                "NEGOTIATION",
                "BOOKING_CONFIRMED",
                "NOT_INTERESTED",
                "INVALID",
            ]
            curr_idx = statuses.index(detail["crm_status"]) if detail["crm_status"] in statuses else 0
            new_status = st.selectbox("CRM Status", statuses, index=curr_idx)
            booking_val = st.text_input(
                "Booking Value (INR, optional)",
                value=str(detail.get("booking_value") or ""),
            )
            status_note = st.text_input("Status Note")
            if st.form_submit_button("Update Status"):
                try:
                    client.update_lead_status(
                        detail["id"],
                        crm_status=new_status,
                        notes=status_note,
                        booking_value=booking_val or None,
                    )
                    st.success("CRM status updated.")
                    st.rerun()
                except APIError as exc:
                    st.error(exc.message)

        with crm_col2, st.form(f"crm_activity_form_{detail['id']}"):
            act_type = st.selectbox("Activity Type", ["CONTACT_ATTEMPT", "NOTE"])
            channel = st.selectbox("Channel", ["", "PHONE", "WHATSAPP", "EMAIL", "IN_PERSON", "OTHER"])
            act_notes = st.text_area("Activity / Outreach Notes")
            if st.form_submit_button("Log Activity"):
                try:
                    client.add_lead_activity(
                        detail["id"],
                        activity_type=act_type,
                        contact_channel=channel,
                        notes=act_notes,
                    )
                    st.success("Activity logged.")
                    st.rerun()
                except APIError as exc:
                    st.error(exc.message)

        activities = detail.get("activities", [])
        if activities:
            st.dataframe(
                pd.DataFrame(activities)[
                    ["occurred_at", "activity_type", "contact_channel", "new_status", "notes", "actor_email"]
                ],
                use_container_width=True,
                hide_index=True,
            )
