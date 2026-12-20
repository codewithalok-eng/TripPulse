from uuid import UUID

from django.db.models import QuerySet

from apps.accounts.models import User
from apps.organizations.models import (
    Invitation,
    Organization,
    OrganizationMembership,
    OrganizationStatus,
)


def get_user_memberships(user: User) -> QuerySet[OrganizationMembership]:
    """Return active memberships for a user across active organizations."""
    return (
        OrganizationMembership.objects.select_related("organization", "role")
        .filter(
            user=user,
            is_active=True,
            organization__status=OrganizationStatus.ACTIVE,
        )
        .order_by("organization__name")
    )


def get_active_membership(
    *,
    user: User,
    organization_id: UUID | str,
) -> OrganizationMembership | None:
    """Return the user's active membership for a specific active organization, or None."""
    return (
        OrganizationMembership.objects.for_organization(organization_id)
        .select_related("organization", "role")
        .filter(
            user=user,
            is_active=True,
            organization__status=OrganizationStatus.ACTIVE,
        )
        .first()
    )


def list_organization_members(*, organization: Organization) -> QuerySet[OrganizationMembership]:
    """Return all memberships scoped strictly to the given organization."""
    return (
        OrganizationMembership.objects.for_organization(organization.id)
        .select_related("user", "role")
        .order_by("role__code", "user__email")
    )


def list_organization_invitations(*, organization: Organization) -> QuerySet[Invitation]:
    """Return invitations scoped strictly to the given organization."""
    return (
        Invitation.objects.for_organization(organization.id)
        .select_related("role", "invited_by", "accepted_by")
        .order_by("-created_at")
    )
