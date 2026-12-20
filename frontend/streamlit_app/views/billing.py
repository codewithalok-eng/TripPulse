import pandas as pd
import streamlit as st

from streamlit_app.api_client import APIError, BackendAPIClient


def render_billing_page(client: BackendAPIClient) -> None:
    """Display active subscription usage quotas, plan catalog, checkout, and payment history."""
    st.header("Subscription Plan & Usage Quotas")

    try:
        current = client.get_current_subscription()
        plans = client.list_subscription_plans()
    except APIError as exc:
        st.error(f"Could not load subscription data: {exc.message}")
        return

    sub = current["subscription"]
    usage = current["usage"]
    plan = sub["plan"]

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Current Plan", f"{plan['name']} ({sub['status']})")
    c2.metric("Hotels Used", f"{usage['active_hotels']} / {usage['max_hotels']}")
    c3.metric(
        "Monthly Searches",
        f"{usage['search_jobs_used']} / {usage['monthly_search_limit']}",
    )
    c4.metric(
        "Team Seats",
        f"{usage['team_members_and_pending_invites']} / {usage['max_team_members']}",
    )

    st.divider()
    st.subheader("Available Plans")
    if plans:
        st.dataframe(
            pd.DataFrame(plans)[
                [
                    "code",
                    "name",
                    "monthly_price_inr",
                    "max_hotels",
                    "monthly_search_limit",
                    "monthly_ai_extraction_limit",
                    "max_team_members",
                ]
            ],
            use_container_width=True,
            hide_index=True,
        )

    st.subheader("Upgrade / Renew Subscription")
    plan_codes = [p["code"] for p in plans]
    selected_code = st.selectbox("Select Plan", options=plan_codes)
    if st.button("Initiate Checkout", type="primary"):
        try:
            order = client.create_checkout(plan_code=selected_code)
            st.session_state["pending_checkout_order"] = order
            st.success(
                f"Created order {order['gateway_order_id']} for INR {order['amount']} "
                f"via {order['gateway_provider']}."
            )
        except APIError as exc:
            st.error(exc.message)

    pending = st.session_state.get("pending_checkout_order")
    if pending:
        with st.form("confirm_mock_payment_form"):
            st.caption(f"Confirm payment for Order `{pending['gateway_order_id']}`")
            pay_id = st.text_input("Gateway Payment ID", value="pay_demo_001")
            sig = st.text_input("Gateway Signature", value="mock-valid-signature")
            if st.form_submit_button("Confirm Payment"):
                try:
                    client.confirm_payment(
                        gateway_order_id=pending["gateway_order_id"],
                        gateway_payment_id=pay_id,
                        gateway_signature=sig,
                    )
                    st.session_state.pop("pending_checkout_order", None)
                    st.success("Subscription activated!")
                    st.rerun()
                except APIError as exc:
                    st.error(exc.message)

    try:
        txns = client.list_billing_transactions()
        if txns:
            st.subheader("Billing History")
            st.dataframe(
                pd.DataFrame(txns)[
                    [
                        "created_at",
                        "target_plan_code",
                        "transaction_type",
                        "amount",
                        "currency",
                        "status",
                        "gateway_order_id",
                    ]
                ],
                use_container_width=True,
                hide_index=True,
            )
    except APIError:
        pass
