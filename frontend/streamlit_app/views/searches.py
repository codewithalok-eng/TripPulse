import pandas as pd
import streamlit as st

from streamlit_app.api_client import APIError, BackendAPIClient


def render_searches_page(client: BackendAPIClient) -> None:
    """Trigger multi-source Web/Social discovery jobs and inspect generated queries & URLs."""
    st.header("Search Discovery & Monitoring")

    try:
        hotels = client.list_hotels(page_size=100).get("results", [])
        sources = client.list_sources()
    except APIError as exc:
        st.error(f"Could not load search prerequisites: {exc.message}")
        return

    if not hotels:
        st.info("Register a hotel first before running discovery searches.")
        return

    hotel_map = {f"{h['name']} ({h['city']})": h["id"] for h in hotels}
    source_map = {
        f"{s['name']} [{s['source_type']}]": s["code"]
        for s in sources
        if s.get("is_active")
    }
    with st.form("trigger_search_form"):
        c1, c2 = st.columns([3, 1])
        selected_label = c1.selectbox("Select Hotel", options=list(hotel_map.keys()))
        max_q = c2.number_input("Max Queries", min_value=1, max_value=25, value=5)
        selected_source_labels = st.multiselect(
            "Discovery Sources (Web Search & Social APIs)",
            options=list(source_map.keys()),
            default=list(source_map.keys()),
        )
        if st.form_submit_button("Run Discovery Search Now", type="primary"):
            try:
                job = client.create_search_job(
                    hotel_id=hotel_map[selected_label],
                    max_queries=int(max_q),
                    source_codes=[source_map[lbl] for lbl in selected_source_labels] or None,
                )
                st.success(f"Search job {job['id']} created (Status: {job['status']}).")
                st.rerun()
            except APIError as exc:
                st.error(f"{exc.code}: {exc.message}")

    st.subheader("Recent Search Jobs")
    try:
        jobs = client.list_search_jobs(page_size=25).get("results", [])
    except APIError as exc:
        st.error(f"Could not fetch search jobs: {exc.message}")
        return

    if not jobs:
        st.info("No search jobs executed yet.")
        return

    df_jobs = pd.DataFrame(jobs)[
        [
            "id",
            "hotel_name",
            "hotel_city",
            "trigger_type",
            "status",
            "executed_queries",
            "total_queries",
            "total_results",
            "created_at",
        ]
    ]
    st.dataframe(df_jobs, use_container_width=True, hide_index=True)

    selected_job_id = st.selectbox("Inspect Search Job Details", options=[j["id"] for j in jobs])
    if selected_job_id:
        try:
            detail = client.get_search_job(selected_job_id)
        except APIError as exc:
            st.error(exc.message)
            return

        c1, c2 = st.columns(2)
        with c1:
            st.markdown("**Generated Search Queries**")
            if detail.get("queries"):
                st.dataframe(
                    pd.DataFrame(detail["queries"])[["query_text", "query_strategy", "status", "result_count"]],
                    use_container_width=True,
                    hide_index=True,
                )
        with c2:
            st.markdown("**Discovered Public Results**")
            if detail.get("results"):
                st.dataframe(
                    pd.DataFrame(detail["results"])[["title_snippet", "source_domain", "canonical_url"]],
                    use_container_width=True,
                    hide_index=True,
                )
