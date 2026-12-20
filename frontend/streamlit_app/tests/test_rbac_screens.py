from streamlit.testing.v1 import AppTest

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


def test_super_admin_and_team_screens_render_without_exceptions():
    super_admin_script = """
from unittest.mock import MagicMock
from streamlit_app.views.super_admin import render_super_admin_page

client = MagicMock()
client.get_super_admin_overview.return_value = {
    "organizations": {"total": 2},
    "active_hotels": 3,
    "ai_consumption": {"estimated_cost_usd": "0.0012"},
    "billing": {"paid_revenue_inr": "0.00"},
}
client.list_super_admin_organizations.return_value = [
    {"id": "org-1", "name": "Nexus Hospitality", "status": "ACTIVE", "hotel_count": 2}
]
client.list_super_admin_hotels.return_value = [
    {"id": "h-1", "organization": "Nexus Hospitality", "name": "Hotel Nexus", "city": "Lucknow", "state": "UP", "total_rooms": 45, "max_group_capacity": 65, "is_active": True}
]
client.list_super_admin_plans.return_value = [
    {"id": "p-1", "code": "STARTER", "name": "Starter", "max_hotels": 1, "monthly_search_limit": 50, "monthly_price_inr": "1999.00"}
]
client.list_super_admin_sources.return_value = [
    {"id": "s-1", "code": "mock_search", "name": "Mock Search", "is_active": True, "respects_robots_txt": True}
]
client.get_super_admin_failed_jobs.return_value = {"search_jobs": [], "collection_runs": [], "extraction_runs": []}
client.list_audit_logs.return_value = {"results": []}
render_super_admin_page(client)
"""
    at_sa = AppTest.from_string(super_admin_script).run()
    assert not at_sa.exception
    assert at_sa.header[0].value == "SaaS Platform Super Admin Console"

    team_script = """
from unittest.mock import MagicMock
from streamlit_app.views.team import render_team_page

client = MagicMock()
client.list_organization_members.return_value = [
    {
        "id": "m-1",
        "user": "u-1",
        "user_full_name": "Aarav Verma",
        "user_email": "owner@nexushospitality.demo",
        "role_code": "ORG_OWNER",
        "role_name": "Organization Owner",
        "is_active": True,
        "joined_at": "2026-12-20T10:00:00Z",
    }
]
client.list_organization_invitations.return_value = []
render_team_page(client, organization_id="org-1", actor_role_code="ORG_OWNER")
"""
    at_team = AppTest.from_string(team_script).run()
    assert not at_team.exception
    assert at_team.header[0].value == "Team Members & Staff Invitations"
