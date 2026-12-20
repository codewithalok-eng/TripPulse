from django.conf import settings
from django.db import models
from django.db.models import Q

from apps.core.models import TenantScopedModel
from apps.leads.models import LeadMatch


class LeadActivityType(models.TextChoices):
    NOTE = "NOTE", "Internal Note"
    STATUS_CHANGE = "STATUS_CHANGE", "Status Change"
    ASSIGNMENT = "ASSIGNMENT", "Lead Assigned"
    CONTACT_ATTEMPT = "CONTACT_ATTEMPT", "Contact Attempt"
    BOOKING_CONVERSION = "BOOKING_CONVERSION", "Booking Confirmed"


class ContactChannel(models.TextChoices):
    PHONE = "PHONE", "Phone Call"
    WHATSAPP = "WHATSAPP", "WhatsApp"
    EMAIL = "EMAIL", "Email"
    IN_PERSON = "IN_PERSON", "In-Person / Meeting"
    OTHER = "OTHER", "Other"


class LeadAssignment(TenantScopedModel):
    """Tracks ownership of a LeadMatch by an organization staff member."""

    lead_match = models.ForeignKey(
        LeadMatch,
        on_delete=models.CASCADE,
        related_name="assignments",
    )
    assigned_to = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="assigned_leads",
    )
    assigned_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="delegated_leads",
    )
    is_current = models.BooleanField(default=True, db_index=True)
    assigned_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "crm_lead_assignment"
        ordering = ["-assigned_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["lead_match"],
                condition=Q(is_current=True),
                name="uq_crm_single_current_assignment",
            ),
        ]
        indexes = [
            models.Index(fields=["organization", "assigned_to", "is_current"]),
        ]

    def __str__(self) -> str:
        return f"Assignment({self.lead_match_id} -> {self.assigned_to_id}, current={self.is_current})"


class LeadActivity(TenantScopedModel):
    """Immutable CRM audit trail of notes, outreach attempts, and status changes."""

    lead_match = models.ForeignKey(
        LeadMatch,
        on_delete=models.CASCADE,
        related_name="activities",
    )
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="lead_activities",
    )
    activity_type = models.CharField(
        max_length=24,
        choices=LeadActivityType.choices,
        db_index=True,
    )
    contact_channel = models.CharField(
        max_length=20,
        choices=ContactChannel.choices,
        blank=True,
        default="",
    )
    previous_status = models.CharField(max_length=24, blank=True, default="")
    new_status = models.CharField(max_length=24, blank=True, default="")
    notes = models.TextField(blank=True)
    booking_value = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    occurred_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        db_table = "crm_lead_activity"
        ordering = ["-occurred_at"]
        indexes = [
            models.Index(fields=["organization", "lead_match", "-occurred_at"]),
            models.Index(fields=["organization", "actor", "-occurred_at"]),
        ]

    def __str__(self) -> str:
        return f"LeadActivity({self.activity_type} on {self.lead_match_id})"
