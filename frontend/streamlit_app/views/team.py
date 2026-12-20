import pandas as pd
import streamlit as st

from streamlit_app.api_client import APIError, BackendAPIClient


def render_team_page(
    client: BackendAPIClient,
    *,
    organization_id: str,
    actor_role_code: str,
) -> None:
    """Render organization member management and email invitation workflows (ORG_OWNER / ORG_ADMIN)."""
    st.header("Team Members & Staff Invitations")

    try:
        members = client.list_organization_members(organization_id)
        invitations = client.list_organization_invitations(organization_id)
    except APIError as exc:
        st.error(f"Could not load team data: {exc.message}")
        return

    st.subheader("Active & Past Organization Members")
    if members:
        st.dataframe(
            pd.DataFrame(members)[
                ["user_full_name", "user_email", "role_code", "role_name", "is_active", "joined_at"]
            ],
            use_container_width=True,
            hide_index=True,
        )

    c_invite, c_manage = st.columns(2)
    with c_invite:
        st.subheader("Invite New Staff Member")
        invitable_roles = ["ORG_ADMIN", "HOTEL_MANAGER", "HOTEL_SALES_EXEC"]
        if actor_role_code == "ORG_OWNER":
            invitable_roles.insert(0, "ORG_OWNER")
        with st.form("invite_member_form"):
            email = st.text_input("Work Email", placeholder="manager@nexushospitality.demo")
            role_code = st.selectbox("Assign Role", options=invitable_roles)
            if st.form_submit_button("Send Invitation", type="primary"):
                try:
                    inv = client.invite_organization_member(
                        organization_id,
                        email=email,
                        role_code=role_code,
                    )
                    st.success(f"Invitation sent to {inv['email']} as {inv['role_code']}.")
                    st.rerun()
                except APIError as exc:
                    st.error(f"{exc.code}: {exc.message}")

    with c_manage:
        st.subheader("Manage Member Role / Status")
        if members:
            member_map = {
                f"{m['user_email']} ({m['role_code']} | active={m['is_active']})": m
                for m in members
            }
            editable_roles = ["ORG_ADMIN", "HOTEL_MANAGER", "HOTEL_SALES_EXEC"]
            if actor_role_code == "ORG_OWNER":
                editable_roles.insert(0, "ORG_OWNER")
            with st.form("update_member_form"):
                sel_label = st.selectbox("Select Member", options=list(member_map.keys()))
                sel_member = member_map[sel_label]
                curr_role = (
                    sel_member["role_code"]
                    if sel_member["role_code"] in editable_roles
                    else editable_roles[-1]
                )
                new_role = st.selectbox(
                    "New Role",
                    options=editable_roles,
                    index=editable_roles.index(curr_role),
                )
                active_flag = st.checkbox("Is Active", value=bool(sel_member["is_active"]))
                if st.form_submit_button("Update Member"):
                    try:
                        client.update_organization_member(
                            organization_id,
                            sel_member["id"],
                            role_code=new_role,
                            is_active=active_flag,
                        )
                        st.success("Member updated.")
                        st.rerun()
                    except APIError as exc:
                        st.error(f"{exc.code}: {exc.message}")

    st.subheader("Invitation History")
    if invitations:
        st.dataframe(
            pd.DataFrame(invitations)[
                ["email", "role_code", "status", "invited_by_email", "expires_at", "created_at"]
            ],
            use_container_width=True,
            hide_index=True,
        )
    else:
        st.info("No invitations sent yet.")
