from uuid import UUID

from rest_framework.exceptions import ValidationError
from rest_framework.permissions import BasePermission
from rest_framework.request import Request
from rest_framework.views import APIView

from apps.accounts.models import User
from apps.organizations.models import Organization, OrganizationMembership
from apps.organizations.selectors import get_active_membership, get_user_memberships
from common.exceptions import TenantIsolationError


def resolve_tenant_from_request(
    request: Request,
    *,
    url_organization_id: UUID | str | None = None,
) -> tuple[Organization, OrganizationMembership]:
    """
    Resolve and validate the active tenant Organization and membership for an API call.

    Resolution priority:
    1. Reject mismatch if both URL `organization_id` and `X-Organization-ID` header exist.
    2. Use explicit `X-Organization-ID` (or URL `organization_id`) and verify active membership.
    3. Auto-select if the authenticated user belongs to exactly one active organization.
    4. Require `X-Organization-ID` with 400 if the user belongs to multiple organizations.
    """
    user = request.user
    if not isinstance(user, User) or not user.is_authenticated:
        raise TenantIsolationError("Authentication is required.")

    header_org_id = request.headers.get("X-Organization-ID")
    target_org_id: str | None = str(url_organization_id) if url_organization_id else None

    if header_org_id:
        try:
            UUID(header_org_id)
        except ValueError as exc:
            raise ValidationError({"X-Organization-ID": ["Invalid organization UUID."]}) from exc

        if target_org_id and target_org_id != header_org_id:
            raise TenantIsolationError(
                "X-Organization-ID header does not match the requested organization."
            )
        target_org_id = header_org_id

    if target_org_id:
        membership = get_active_membership(user=user, organization_id=target_org_id)
        if membership is None:
            raise TenantIsolationError()
        request.organization = membership.organization  # type: ignore[attr-defined]
        request.membership = membership  # type: ignore[attr-defined]
        return membership.organization, membership

    memberships = list(get_user_memberships(user)[:2])
    if len(memberships) == 1:
        membership = memberships[0]
        request.organization = membership.organization  # type: ignore[attr-defined]
        request.membership = membership  # type: ignore[attr-defined]
        return membership.organization, membership

    if not memberships:
        raise TenantIsolationError("You do not belong to any active organization.")

    raise ValidationError(
        {
            "X-Organization-ID": [
                "Multiple organizations found for this user; specify X-Organization-ID header."
            ]
        }
    )


class IsOrganizationMember(BasePermission):
    """Require an active membership in the resolved organization."""

    def has_permission(self, request: Request, view: APIView) -> bool:
        url_org_id = view.kwargs.get("organization_id")
        resolve_tenant_from_request(request, url_organization_id=url_org_id)
        return True


class HasOrganizationPermission(BasePermission):
    """Check RBAC permission string against the resolved OrganizationMembership role."""

    required_permission: str = ""

    def __init__(self, required_permission: str = "") -> None:
        if required_permission:
            self.required_permission = required_permission

    def has_permission(self, request: Request, view: APIView) -> bool:
        url_org_id = view.kwargs.get("organization_id")
        _, membership = resolve_tenant_from_request(request, url_organization_id=url_org_id)
        perm = getattr(view, "required_org_permission", self.required_permission)
        if not perm:
            return True
        return membership.role.has_permission(perm)
