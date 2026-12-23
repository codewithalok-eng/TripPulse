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


def test_signup_ui_surfaces_validation_errors_and_unassigned_onboarding(monkeypatch):
    from pathlib import Path

    import httpx
    import respx

    monkeypatch.setenv("API_BASE_URL", "http://api.test/api/v1")
    app_path = str(Path(__file__).resolve().parents[1] / "app.py")

    with respx.mock(assert_all_called=False) as router:
        router.post("http://api.test/api/v1/auth/register/").mock(
            side_effect=[
                httpx.Response(
                    400,
                    json={
                        "error": {
                            "code": "INVALID",
                            "message": "Request validation failed.",
                            "details": {"password": ["Ensure this field has at least 10 characters."]},
                        }
                    },
                ),
                httpx.Response(
                    201,
                    json={"id": "u-new", "email": "new@hotel.test", "is_email_verified": False},
                ),
            ]
        )
        router.post("http://api.test/api/v1/auth/resend-verification/").mock(
            return_value=httpx.Response(200, json={"message": "Verification resent."})
        )
        router.post("http://api.test/api/v1/auth/verify-email/").mock(
            return_value=httpx.Response(200, json={"email": "new@hotel.test", "is_email_verified": True})
        )

        at = AppTest.from_file(app_path).run()
        assert not at.exception
        # First registration attempt fails validation and surfaces the password field message.
        full_name_box = next(w for w in at.text_input if w.label == "Full Name")
        email_box = next(w for w in at.text_input if w.label == "Email")
        pass_box = next(w for w in at.text_input if w.label.startswith("Password (min 10"))
        full_name_box.set_value("Aarav Test")
        email_box.set_value("new@hotel.test")
        pass_box.set_value("short")
        reg_btn = next(b for b in at.button if b.label == "Register")
        reg_btn.click().run()
        assert any("password: Ensure this field has at least 10 characters." in e.value for e in at.error)

        # Second registration attempt succeeds and pre-fills pending_verify_email for OTP & resend.
        full_name_box = next(w for w in at.text_input if w.label == "Full Name")
        email_box = next(w for w in at.text_input if w.label == "Email")
        pass_box = next(w for w in at.text_input if w.label.startswith("Password (min 10"))
        full_name_box.set_value("Aarav Test")
        email_box.set_value("new@hotel.test")
        pass_box.set_value("StrongPassword!2026")
        next(b for b in at.button if b.label == "Register").click().run()
        assert any("Account registered!" in s.value for s in at.success)
        assert at.session_state["pending_verify_email"] == "new@hotel.test"

        # 6-digit OTP verification submits cleanly.
        otp_box = next(w for w in at.text_input if w.label == "6-Digit Verification OTP")
        otp_box.set_value("123456")
        next(b for b in at.button if b.label == "Verify OTP").click().run()
        assert any("Email verified!" in s.value for s in at.success)

        # Resend verification submits cleanly.
        next(b for b in at.button if b.label == "Resend Verification Email").click().run()
        assert any("Verification resent." in s.value for s in at.success)


def test_unassigned_user_sees_main_onboarding_cards_for_org_owner_or_invite(monkeypatch):
    from pathlib import Path

    import httpx
    import respx

    monkeypatch.setenv("API_BASE_URL", "http://api.test/api/v1")
    app_path = str(Path(__file__).resolve().parents[1] / "app.py")

    with respx.mock(assert_all_called=False) as router:
        router.get("http://api.test/api/v1/organizations/me/").mock(
            return_value=httpx.Response(200, json=[])
        )
        at = AppTest.from_file(app_path)
        at.session_state["access_token"] = "acc-1"
        at.session_state["refresh_token"] = "ref-1"
        at.session_state["user"] = {
            "id": "u-new",
            "email": "new@hotel.test",
            "full_name": "New Owner",
            "is_super_admin": False,
        }
        at.run()
        assert not at.exception
        assert any("UNASSIGNED" in i.value for i in at.info)
        assert any("Finish Account Onboarding" in s.value for s in at.subheader)
