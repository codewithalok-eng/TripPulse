from streamlit_app.rbac import resolve_role_context


def _membership(role_code: str, role_name: str, perms: list[str]) -> dict:
    return {
        "organization": {"id": "org-1", "name": "Nexus Hospitality"},
        "role": {"code": role_code, "name": role_name, "permissions": perms},
    }


def test_role_based_screen_bifurcation_matches_wireframes():
    super_admin_ctx = resolve_role_context(
        user={"is_super_admin": True},
        active_membership=None,
    )
    assert super_admin_ctx.role_code == "SUPER_ADMIN"
    assert super_admin_ctx.default_nav == "Super Admin"
    assert super_admin_ctx.nav_items == ("Super Admin", "Website Tour")

    owner_ctx = resolve_role_context(
        user={"is_super_admin": False},
        active_membership=_membership(
            "ORG_OWNER",
            "Organization Owner",
            [
                "org.view",
                "org.manage",
                "billing.manage",
                "members.manage",
                "hotels.manage",
                "search.manage",
                "leads.view",
                "leads.assign",
                "crm.manage",
                "reports.export",
            ],
        ),
    )
    assert owner_ctx.default_nav == "Overview"
    assert "Billing & Plan" in owner_ctx.nav_items
    assert "Team & Invites" in owner_ctx.nav_items
    assert "Super Admin" not in owner_ctx.nav_items

    admin_ctx = resolve_role_context(
        user={"is_super_admin": False},
        active_membership=_membership(
            "ORG_ADMIN",
            "Organization Admin",
            [
                "org.view",
                "org.manage",
                "members.manage",
                "hotels.manage",
                "search.manage",
                "leads.view",
                "leads.assign",
                "crm.manage",
                "reports.export",
            ],
        ),
    )
    assert "Billing & Plan" not in admin_ctx.nav_items
    assert "Team & Invites" in admin_ctx.nav_items

    manager_ctx = resolve_role_context(
        user={"is_super_admin": False},
        active_membership=_membership(
            "HOTEL_MANAGER",
            "Hotel Manager",
            [
                "org.view",
                "hotels.manage",
                "search.manage",
                "leads.view",
                "leads.assign",
                "crm.manage",
                "reports.export",
            ],
        ),
    )
    assert "Hotels & Config" in manager_ctx.nav_items
    assert "Search Discovery" in manager_ctx.nav_items
    assert "Billing & Plan" not in manager_ctx.nav_items
    assert "Team & Invites" not in manager_ctx.nav_items

    sales_ctx = resolve_role_context(
        user={"is_super_admin": False},
        active_membership=_membership(
            "HOTEL_SALES_EXEC",
            "Hotel Sales Executive",
            ["org.view", "leads.view", "crm.manage"],
        ),
    )
    assert sales_ctx.nav_items == (
        "Overview",
        "Qualified Leads",
        "CRM Performance",
        "Website Tour",
    )
