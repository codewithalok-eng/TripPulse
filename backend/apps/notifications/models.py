from django.conf import settings
from django.db import models

from apps.core.models import TenantScopedModel


class NotificationChannel(models.TextChoices):
    IN_APP = "IN_APP", "In-App"
    EMAIL = "EMAIL", "Email"


class NotificationCategory(models.TextChoices):
    HIGH_PRIORITY_LEAD = "HIGH_PRIORITY_LEAD", "High Priority Lead"
    SEARCH_COMPLETED = "SEARCH_COMPLETED", "Search Completed"
    QUOTA_WARNING = "QUOTA_WARNING", "Quota Warning"
    SYSTEM = "SYSTEM", "System"


class Notification(TenantScopedModel):
    """Tenant-scoped notification delivered to an organization user."""

    recipient = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="notifications",
    )
    channel = models.CharField(
        max_length=16,
        choices=NotificationChannel.choices,
        default=NotificationChannel.IN_APP,
    )
    category = models.CharField(
        max_length=32,
        choices=NotificationCategory.choices,
        default=NotificationCategory.SYSTEM,
        db_index=True,
    )
    title = models.CharField(max_length=255)
    body = models.TextField()
    is_read = models.BooleanField(default=False, db_index=True)
    read_at = models.DateTimeField(null=True, blank=True)
    metadata = models.JSONField(default=dict)

    class Meta:
        db_table = "notifications_notification"
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["organization", "recipient", "is_read", "-created_at"]),
        ]

    def __str__(self) -> str:
        return f"Notification({self.recipient_id}: {self.title})"
