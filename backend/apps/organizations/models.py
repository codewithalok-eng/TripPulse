from datetime import timedelta

from django.conf import settings
from django.db import models
from django.utils import timezone

from apps.core.models import BaseModel, TenantManager


class RoleCode(models.TextChoices):
    ORG_OWNER = "ORG_OWNER", "Organization Owner"
    ORG_ADMIN = "ORG_ADMIN", "Organization Admin"
    HOTEL_MANAGER = "HOTEL_MANAGER", "Hotel Manager"
    HOTEL_SALES_EXEC = "HOTEL_SALES_EXEC", "Hotel Sales Executive"


ROLE_PERMISSION_CATALOG: dict[str, dict[str, object]] = {
    RoleCode.ORG_OWNER: {
        "name": "Organization Owner",
        "description": "Full organization, billing, staff, hotel, search, and CRM control.",
        "permissions": [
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
    },
    RoleCode.ORG_ADMIN: {
        "name": "Organization Admin",
        "description": "Manage organization staff, hotels, searches, leads, and reports.",
        "permissions": [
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
    },
    RoleCode.HOTEL_MANAGER: {
        "name": "Hotel Manager",
        "description": "Manage assigned hotels, search configurations, lead assignments, and exports.",
        "permissions": [
            "org.view",
            "hotels.manage",
            "search.manage",
            "leads.view",
            "leads.assign",
            "crm.manage",
            "reports.export",
        ],
    },
    RoleCode.HOTEL_SALES_EXEC: {
        "name": "Hotel Sales Executive",
        "description": "Work assigned leads, log outreach activities, and update booking conversions.",
        "permissions": [
            "org.view",
            "leads.view",
            "crm.manage",
        ],
    },
}


class OrganizationStatus(models.TextChoices):
    ACTIVE = "ACTIVE", "Active"
    SUSPENDED = "SUSPENDED", "Suspended"
    INACTIVE = "INACTIVE", "Inactive"


class InvitationStatus(models.TextChoices):
    PENDING = "PENDING", "Pending"
    ACCEPTED = "ACCEPTED", "Accepted"
    REVOKED = "REVOKED", "Revoked"
    EXPIRED = "EXPIRED", "Expired"


class Role(BaseModel):
    """Organization-scoped role defining RBAC permissions."""

    code = models.CharField(max_length=40, unique=True, choices=RoleCode.choices)
    name = models.CharField(max_length=100)
    description = models.TextField(blank=True)
    permissions = models.JSONField(default=list)
    is_system_role = models.BooleanField(default=True)

    class Meta:
        db_table = "organizations_role"
        ordering = ["code"]

    def __str__(self) -> str:
        return f"{self.name} ({self.code})"

    def has_permission(self, perm_code: str) -> bool:
        return perm_code in (self.permissions or [])


class Organization(BaseModel):
    """Tenant root entity representing a hospitality company or hotel group."""

    name = models.CharField(max_length=200)
    slug = models.SlugField(max_length=220, unique=True)
    status = models.CharField(
        max_length=20,
        choices=OrganizationStatus.choices,
        default=OrganizationStatus.ACTIVE,
        db_index=True,
    )
    contact_email = models.EmailField(max_length=255, blank=True)
    phone = models.CharField(max_length=32, blank=True)
    country = models.CharField(max_length=100, default="India")
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="created_organizations",
    )

    class Meta:
        db_table = "organizations_organization"
        ordering = ["name"]

    def __str__(self) -> str:
        return self.name


class OrganizationMembership(BaseModel):
    """Links a user to an organization with a specific RBAC role."""

    organization = models.ForeignKey(
        Organization,
        on_delete=models.CASCADE,
        related_name="memberships",
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="organization_memberships",
    )
    role = models.ForeignKey(
        Role,
        on_delete=models.PROTECT,
        related_name="memberships",
    )
    is_active = models.BooleanField(default=True, db_index=True)
    joined_at = models.DateTimeField(default=timezone.now)

    objects = TenantManager()

    class Meta:
        db_table = "organizations_membership"
        constraints = [
            models.UniqueConstraint(
                fields=["organization", "user"],
                name="uq_org_membership_org_user",
            ),
        ]
        indexes = [
            models.Index(fields=["user", "is_active"]),
            models.Index(fields=["organization", "is_active"]),
        ]

    def __str__(self) -> str:
        return f"{self.user} @ {self.organization} ({self.role.code})"


class Invitation(BaseModel):
    """Tokenized email invitation for onboarding staff into an organization."""

    organization = models.ForeignKey(
        Organization,
        on_delete=models.CASCADE,
        related_name="invitations",
    )
    role = models.ForeignKey(
        Role,
        on_delete=models.PROTECT,
        related_name="invitations",
    )
    invited_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="sent_invitations",
    )
    email = models.EmailField(max_length=255, db_index=True)
    token_hash = models.CharField(max_length=64, unique=True)
    status = models.CharField(
        max_length=20,
        choices=InvitationStatus.choices,
        default=InvitationStatus.PENDING,
        db_index=True,
    )
    expires_at = models.DateTimeField()
    accepted_at = models.DateTimeField(null=True, blank=True)
    accepted_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="accepted_invitations",
    )

    objects = TenantManager()

    class Meta:
        db_table = "organizations_invitation"
        indexes = [
            models.Index(fields=["organization", "email", "status"]),
        ]

    @classmethod
    def default_expiry(cls) -> timezone.datetime:
        return timezone.now() + timedelta(days=7)

    @property
    def is_expired(self) -> bool:
        return timezone.now() >= self.expires_at

    def __str__(self) -> str:
        return f"Invite {self.email} -> {self.organization} ({self.status})"
