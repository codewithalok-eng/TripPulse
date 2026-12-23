from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class RoleContext:
    role_code: str
    role_label: str
    scope_summary: str
    permissions: frozenset[str]
    nav_items: tuple[str, ...]
    default_nav: str
    is_super_admin: bool


ROLE_SCOPE_SUMMARIES: dict[str, str] = {
    "SUPER_ADMIN": (
        "Platform-wide organizations, registered hotels, AI/search costs, plans, "
        "sources, failed jobs, and audit logs."
    ),
    "ORG_OWNER": (
        "Full organization control: billing, hotels, team invitations, discovery searches, "
        "lead assignment, CRM, and Excel exports."
    ),
    "ORG_ADMIN": (
        "Organization operations: hotels, team invitations (non-owner), discovery searches, "
        "lead assignment, CRM, and Excel exports."
    ),
    "HOTEL_MANAGER": (
        "Property & lead operations: hotel configs, Web/Social discovery, lead assignment, "
        "CRM conversion, and Excel exports."
    ),
    "HOTEL_SALES_EXEC": (
        "Outbound sales desk: qualified leads, contacts, itinerary evidence, "
        "outreach logging, and booking conversions."
    ),
}


def resolve_role_context(
    *,
    user: dict[str, Any],
    active_membership: dict[str, Any] | None,
) -> RoleContext:
    """Compute exact UI navigation tabs and permission flags from user + active org role."""
    is_super_admin = bool(user.get("is_super_admin"))

    if active_membership is None:
        if is_super_admin:
            return RoleContext(
                role_code="SUPER_ADMIN",
                role_label="TripPulse SaaS Super Admin",
                scope_summary=ROLE_SCOPE_SUMMARIES["SUPER_ADMIN"],
                permissions=frozenset(),
                nav_items=("Super Admin", "Website Tour"),
                default_nav="Super Admin",
                is_super_admin=True,
            )
        return RoleContext(
            role_code="UNASSIGNED",
            role_label="New Account (No Organization Yet)",
            scope_summary=(
                "Create a new organization (assigns ORG_OWNER) or accept a team invitation."
            ),
            permissions=frozenset(),
            nav_items=("Account Onboarding", "Website Tour"),
            default_nav="Account Onboarding",
            is_super_admin=False,
        )

    role_data = active_membership.get("role") or {}
    role_code = str(role_data.get("code") or "HOTEL_SALES_EXEC")
    role_name = str(role_data.get("name") or role_code)
    perms = frozenset(str(p) for p in role_data.get("permissions", []))

    items: list[str] = []
    if is_super_admin:
        items.append("Super Admin")
    if "org.view" in perms:
        items.append("Overview")
    if "leads.view" in perms:
        items.append("Qualified Leads")
    if "crm.manage" in perms or "leads.view" in perms:
        items.append("CRM Performance")
    if "search.manage" in perms:
        items.append("Search Discovery")
    if "hotels.manage" in perms:
        items.append("Hotels & Config")
    if "billing.manage" in perms:
        items.append("Billing & Plan")
    if "members.manage" in perms:
        items.append("Team & Invites")
    items.append("Website Tour")

    default_nav = "Super Admin" if is_super_admin else ("Overview" if "Overview" in items else items[0])
    return RoleContext(
        role_code=role_code,
        role_label=role_name,
        scope_summary=ROLE_SCOPE_SUMMARIES.get(role_code, ""),
        permissions=perms,
        nav_items=tuple(items),
        default_nav=default_nav,
        is_super_admin=is_super_admin,
    )
