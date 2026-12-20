from uuid import UUID

from django.core.mail import send_mail
from django.db import transaction
from django.utils import timezone
from django.utils.text import slugify
from rest_framework import status
from rest_framework.exceptions import NotFound, ValidationError

from apps.accounts.models import User, generate_raw_token, hash_token
from apps.organizations.models import (
    ROLE_PERMISSION_CATALOG,
    Invitation,
    InvitationStatus,
    Organization,
    OrganizationMembership,
    OrganizationStatus,
    Role,
    RoleCode,
)
from apps.organizations.selectors import get_active_membership
from apps.subscriptions.services import check_team_member_limit
from common.exceptions import ApplicationError, TenantIsolationError
from config.settings.env import env


class OrganizationPermissionError(ApplicationError):
    status_code = status.HTTP_403_FORBIDDEN
    default_detail = "You do not have permission to perform this organization action."
    default_code = "ORG_PERMISSION_DENIED"


def ensure_default_roles() -> dict[str, Role]:
    """Ensure the canonical system RBAC roles exist in the database."""
    roles: dict[str, Role] = {}
    for code, meta in ROLE_PERMISSION_CATALOG.items():
        role, _ = Role.objects.get_or_create(
            code=code,
            defaults={
                "name": str(meta["name"]),
                "description": str(meta["description"]),
                "permissions": list(meta["permissions"]),  # type: ignore[arg-type]
                "is_system_role": True,
            },
        )
        roles[code] = role
    return roles


def _generate_unique_slug(name: str, requested_slug: str | None = None) -> str:
    base = slugify(requested_slug or name) or "organization"
    candidate = base
    suffix = 2
    while Organization.objects.filter(slug=candidate).exists():
        candidate = f"{base}-{suffix}"
        suffix += 1
    return candidate


@transaction.atomic
def create_organization(
    *,
    creator: User,
    name: str,
    slug: str | None = None,
    contact_email: str = "",
    phone: str = "",
    country: str = "India",
) -> tuple[Organization, OrganizationMembership]:
    """Create a new tenant organization and assign the creator as Organization Owner."""
    roles = ensure_default_roles()
    resolved_slug = _generate_unique_slug(name, slug)
    org = Organization.objects.create(
        name=name.strip(),
        slug=resolved_slug,
        status=OrganizationStatus.ACTIVE,
        contact_email=contact_email.strip().lower() if contact_email else creator.email,
        phone=phone.strip(),
        country=country.strip() or "India",
        created_by=creator,
    )
    membership = OrganizationMembership.objects.create(
        organization=org,
        user=creator,
        role=roles[RoleCode.ORG_OWNER],
        is_active=True,
    )
    return org, membership


@transaction.atomic
def update_organization(
    *,
    actor: User,
    organization: Organization,
    **fields: object,
) -> Organization:
    """Update organization profile fields (requires org.manage permission)."""
    membership = get_active_membership(user=actor, organization_id=organization.id)
    if membership is None or not membership.role.has_permission("org.manage"):
        raise OrganizationPermissionError()

    allowed_fields = {"name", "contact_email", "phone", "country"}
    updated_fields: list[str] = []
    for key, value in fields.items():
        if key in allowed_fields and value is not None:
            setattr(organization, key, value.strip() if isinstance(value, str) else value)
            updated_fields.append(key)

    if updated_fields:
        updated_fields.append("updated_at")
        organization.save(update_fields=updated_fields)
    return organization


@transaction.atomic
def invite_member(
    *,
    actor: User,
    organization: Organization,
    email: str,
    role_code: str,
) -> Invitation:
    """Invite a staff user by email into an organization with RBAC checks."""
    actor_membership = get_active_membership(user=actor, organization_id=organization.id)
    if actor_membership is None or not actor_membership.role.has_permission("members.manage"):
        raise OrganizationPermissionError()

    if role_code == RoleCode.ORG_OWNER and actor_membership.role.code != RoleCode.ORG_OWNER:
        raise OrganizationPermissionError(
            "Only an Organization Owner can invite another Organization Owner."
        )

    check_team_member_limit(organization=organization)

    roles = ensure_default_roles()
    role = roles.get(role_code)
    if role is None:
        raise ValidationError({"role_code": ["Invalid organization role code."]})

    normalized_email = User.objects.normalize_email(email).lower()
    if OrganizationMembership.objects.for_organization(organization.id).filter(
        user__email=normalized_email, is_active=True
    ).exists():
        raise ValidationError({"email": ["This user is already an active member of the organization."]})

    # Revoke prior pending invitations for the same email in this organization.
    Invitation.objects.for_organization(organization.id).filter(
        email=normalized_email,
        status=InvitationStatus.PENDING,
    ).update(status=InvitationStatus.REVOKED, updated_at=timezone.now())

    raw_token = generate_raw_token()
    invitation = Invitation.objects.create(
        organization=organization,
        role=role,
        invited_by=actor,
        email=normalized_email,
        token_hash=hash_token(raw_token),
        status=InvitationStatus.PENDING,
        expires_at=Invitation.default_expiry(),
    )

    invite_url = f"{env.FRONTEND_BASE_URL.rstrip('/')}/accept-invitation?token={raw_token}"
    transaction.on_commit(
        lambda: send_mail(
            subject=f"Invitation to join {organization.name}",
            message=(
                f"You have been invited to join {organization.name} as {role.name}.\n\n"
                f"Token: {raw_token}\n"
                f"Link: {invite_url}\n"
            ),
            from_email=env.DEFAULT_FROM_EMAIL,
            recipient_list=[normalized_email],
            fail_silently=False,
        )
    )
    return invitation


@transaction.atomic
def accept_invitation(*, user: User, token: str) -> OrganizationMembership:
    """Accept a pending invitation; enforces exact email match to prevent token hijacking."""
    invitation = (
        Invitation.objects.select_for_update()
        .select_related("organization", "role")
        .filter(token_hash=hash_token(token), status=InvitationStatus.PENDING)
        .first()
    )
    if invitation is None:
        raise ApplicationError("Invitation token is invalid or no longer pending.", code="INVALID_INVITATION")

    if invitation.is_expired:
        invitation.status = InvitationStatus.EXPIRED
        invitation.save(update_fields=["status", "updated_at"])
        raise ApplicationError("Invitation has expired.", code="INVITATION_EXPIRED")

    if invitation.organization.status != OrganizationStatus.ACTIVE:
        raise TenantIsolationError("Cannot join an inactive or suspended organization.")

    if user.email.lower() != invitation.email.lower():
        raise TenantIsolationError(
            "This invitation was issued for a different email address."
        )

    membership, created = OrganizationMembership.objects.get_or_create(
        organization=invitation.organization,
        user=user,
        defaults={
            "role": invitation.role,
            "is_active": True,
            "joined_at": timezone.now(),
        },
    )
    if not created:
        membership.role = invitation.role
        membership.is_active = True
        membership.save(update_fields=["role", "is_active", "updated_at"])

    invitation.status = InvitationStatus.ACCEPTED
    invitation.accepted_at = timezone.now()
    invitation.accepted_by = user
    invitation.save(update_fields=["status", "accepted_at", "accepted_by", "updated_at"])
    return membership


@transaction.atomic
def update_membership(
    *,
    actor: User,
    organization: Organization,
    membership_id: UUID,
    role_code: str | None = None,
    is_active: bool | None = None,
) -> OrganizationMembership:
    """Update a member's role or active status while protecting the last Organization Owner."""
    actor_membership = get_active_membership(user=actor, organization_id=organization.id)
    if actor_membership is None or not actor_membership.role.has_permission("members.manage"):
        raise OrganizationPermissionError()

    target = (
        OrganizationMembership.objects.for_organization(organization.id)
        .select_for_update()
        .select_related("role", "user")
        .filter(id=membership_id)
        .first()
    )
    if target is None:
        raise NotFound("Organization membership not found.")

    if (
        target.role.code == RoleCode.ORG_OWNER
        and actor_membership.role.code != RoleCode.ORG_OWNER
    ):
        raise OrganizationPermissionError(
            "Only an Organization Owner can modify another Organization Owner."
        )

    if (
        role_code == RoleCode.ORG_OWNER
        and actor_membership.role.code != RoleCode.ORG_OWNER
    ):
        raise OrganizationPermissionError(
            "Only an Organization Owner can promote a member to Organization Owner."
        )

    will_leave_owner_role = (
        target.role.code == RoleCode.ORG_OWNER
        and ((role_code is not None and role_code != RoleCode.ORG_OWNER) or is_active is False)
    )
    if will_leave_owner_role:
        active_owner_count = (
            OrganizationMembership.objects.for_organization(organization.id)
            .filter(role__code=RoleCode.ORG_OWNER, is_active=True)
            .count()
        )
        if active_owner_count <= 1:
            raise ValidationError(
                {"membership": ["Cannot remove or demote the last active Organization Owner."]}
            )

    updated_fields: list[str] = []
    if role_code is not None:
        roles = ensure_default_roles()
        role = roles.get(role_code)
        if role is None:
            raise ValidationError({"role_code": ["Invalid organization role code."]})
        target.role = role
        updated_fields.append("role")

    if is_active is not None:
        target.is_active = is_active
        updated_fields.append("is_active")

    if updated_fields:
        updated_fields.append("updated_at")
        target.save(update_fields=updated_fields)

    return target
