from decimal import Decimal
from uuid import UUID

from django.db import transaction
from rest_framework.exceptions import ValidationError

from apps.accounts.models import User
from apps.crm.models import ContactChannel, LeadActivity, LeadActivityType, LeadAssignment
from apps.leads.models import LeadCRMStatus, LeadMatch
from apps.leads.selectors import get_lead_for_organization
from apps.organizations.models import Organization
from apps.organizations.selectors import get_active_membership


@transaction.atomic
def assign_lead(
    *,
    organization: Organization,
    lead_id: UUID,
    assignee_user_id: UUID,
    assigned_by: User,
) -> LeadAssignment:
    """Assign a LeadMatch to an active member of the same organization."""
    lead = get_lead_for_organization(organization=organization, lead_id=lead_id)
    assignee_membership = get_active_membership(
        user=User(id=assignee_user_id),
        organization_id=organization.id,
    )
    if assignee_membership is None:
        raise ValidationError(
            {"assigned_to": ["Assignee must be an active member of this organization."]}
        )

    assignee = User.objects.get(id=assignee_user_id)

    LeadAssignment.objects.for_organization(organization.id).filter(
        lead_match=lead,
        is_current=True,
    ).update(is_current=False)

    assignment = LeadAssignment.objects.create(
        organization=organization,
        lead_match=lead,
        assigned_to=assignee,
        assigned_by=assigned_by,
        is_current=True,
    )

    LeadActivity.objects.create(
        organization=organization,
        lead_match=lead,
        actor=assigned_by,
        activity_type=LeadActivityType.ASSIGNMENT,
        notes=f"Assigned lead to {assignee.full_name or assignee.email}.",
    )
    return assignment


@transaction.atomic
def update_lead_status(
    *,
    organization: Organization,
    lead_id: UUID,
    actor: User,
    new_status: str,
    notes: str = "",
    booking_value: Decimal | None = None,
) -> LeadMatch:
    """Transition a LeadMatch CRM status and append an audit activity entry."""
    if new_status not in LeadCRMStatus.values:
        raise ValidationError({"crm_status": ["Invalid CRM status."]})

    if booking_value is not None and booking_value < Decimal("0"):
        raise ValidationError({"booking_value": ["Booking value cannot be negative."]})

    lead = get_lead_for_organization(organization=organization, lead_id=lead_id)
    previous_status = lead.crm_status

    lead.crm_status = new_status
    update_fields = ["crm_status", "updated_at"]
    if booking_value is not None:
        lead.booking_value = booking_value
        update_fields.append("booking_value")
    lead.save(update_fields=update_fields)

    act_type = (
        LeadActivityType.BOOKING_CONVERSION
        if new_status == LeadCRMStatus.BOOKING_CONFIRMED
        else LeadActivityType.STATUS_CHANGE
    )
    LeadActivity.objects.create(
        organization=organization,
        lead_match=lead,
        actor=actor,
        activity_type=act_type,
        previous_status=previous_status,
        new_status=new_status,
        notes=notes.strip(),
        booking_value=booking_value,
    )
    return lead


@transaction.atomic
def log_lead_activity(
    *,
    organization: Organization,
    lead_id: UUID,
    actor: User,
    activity_type: str,
    notes: str,
    contact_channel: str = "",
) -> LeadActivity:
    """Record a human-initiated outreach attempt or internal note on a LeadMatch."""
    allowed_types = {LeadActivityType.NOTE, LeadActivityType.CONTACT_ATTEMPT}
    if activity_type not in allowed_types:
        raise ValidationError(
            {"activity_type": ["Only NOTE or CONTACT_ATTEMPT can be logged directly."]}
        )

    if activity_type == LeadActivityType.CONTACT_ATTEMPT:
        if contact_channel not in ContactChannel.values:
            raise ValidationError(
                {"contact_channel": ["Specify a valid contact_channel for contact attempts."]}
            )
    elif contact_channel and contact_channel not in ContactChannel.values:
        raise ValidationError({"contact_channel": ["Invalid contact channel."]})

    if not notes.strip():
        raise ValidationError({"notes": ["Activity notes cannot be empty."]})

    lead = get_lead_for_organization(organization=organization, lead_id=lead_id)
    return LeadActivity.objects.create(
        organization=organization,
        lead_match=lead,
        actor=actor,
        activity_type=activity_type,
        contact_channel=contact_channel,
        notes=notes.strip(),
    )
