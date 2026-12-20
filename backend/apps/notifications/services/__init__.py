from uuid import UUID

from django.utils import timezone
from rest_framework.exceptions import NotFound

from apps.accounts.models import User
from apps.leads.models import LeadMatch, PriorityTier
from apps.notifications.models import (
    Notification,
    NotificationCategory,
    NotificationChannel,
)
from apps.organizations.models import Organization, OrganizationMembership, RoleCode


def notify_high_priority_lead(*, lead_match: LeadMatch) -> list[Notification]:
    """Create in-app notifications for org owners/admins/managers on a HIGH_PRIORITY lead."""
    if lead_match.priority_tier != PriorityTier.HIGH_PRIORITY:
        return []

    recipient_ids = (
        OrganizationMembership.objects.for_organization(lead_match.organization_id)
        .filter(
            is_active=True,
            role__code__in=[RoleCode.ORG_OWNER, RoleCode.ORG_ADMIN, RoleCode.HOTEL_MANAGER],
        )
        .values_list("user_id", flat=True)
        .distinct()
    )
    created: list[Notification] = []
    for uid in recipient_ids:
        notif = Notification.objects.create(
            organization=lead_match.organization,
            recipient_id=uid,
            channel=NotificationChannel.IN_APP,
            category=NotificationCategory.HIGH_PRIORITY_LEAD,
            title=f"High-Priority Lead ({lead_match.total_score}/100) for {lead_match.hotel.name}",
            body=(
                f"{lead_match.trip_package.package_name} "
                f"({lead_match.overnight_classification}) matched {lead_match.hotel.city}."
            ),
            metadata={"lead_id": str(lead_match.id), "hotel_id": str(lead_match.hotel_id)},
        )
        created.append(notif)
    return created


def mark_notification_read(
    *,
    organization: Organization,
    user: User,
    notification_id: UUID,
) -> Notification:
    notif = (
        Notification.objects.for_organization(organization.id)
        .filter(id=notification_id, recipient=user)
        .first()
    )
    if notif is None:
        raise NotFound("Notification not found.")
    if not notif.is_read:
        notif.is_read = True
        notif.read_at = timezone.now()
        notif.save(update_fields=["is_read", "read_at", "updated_at"])
    return notif
