from django.db import models

from apps.advertisements.models import Advertisement
from apps.core.models import BaseModel


class ContactMethodType(models.TextChoices):
    PHONE = "PHONE", "Phone"
    WHATSAPP = "WHATSAPP", "WhatsApp"
    EMAIL = "EMAIL", "Email"
    WEBSITE = "WEBSITE", "Website"
    SOCIAL = "SOCIAL", "Social Profile"


class Contact(BaseModel):
    """Public business entity extracted from travel advertisements."""

    company_name = models.CharField(max_length=255, blank=True, db_index=True)
    contact_person = models.CharField(max_length=255, blank=True)
    city = models.CharField(max_length=120, blank=True)
    website = models.URLField(max_length=300, blank=True)
    address = models.TextField(blank=True)
    social_profile_url = models.URLField(max_length=400, blank=True)
    dedup_key = models.CharField(max_length=64, unique=True)

    class Meta:
        db_table = "contacts_contact"
        ordering = ["company_name", "-created_at"]

    def __str__(self) -> str:
        return self.company_name or self.contact_person or str(self.id)


class ContactMethod(BaseModel):
    """Normalized public communication channel for a Contact."""

    contact = models.ForeignKey(
        Contact,
        on_delete=models.CASCADE,
        related_name="methods",
    )
    method_type = models.CharField(
        max_length=20,
        choices=ContactMethodType.choices,
        db_index=True,
    )
    raw_value = models.CharField(max_length=300)
    normalized_value = models.CharField(max_length=300, db_index=True)
    is_valid = models.BooleanField(default=True)

    class Meta:
        db_table = "contacts_contact_method"
        constraints = [
            models.UniqueConstraint(
                fields=["contact", "method_type", "normalized_value"],
                name="uq_contact_method_type_val",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.method_type}: {self.normalized_value}"


class AdvertisementContact(BaseModel):
    """Links a public Contact to an Advertisement with extraction evidence."""

    advertisement = models.ForeignKey(
        Advertisement,
        on_delete=models.CASCADE,
        related_name="ad_contacts",
    )
    contact = models.ForeignKey(
        Contact,
        on_delete=models.CASCADE,
        related_name="advertisement_links",
    )
    extraction_run = models.ForeignKey(
        "travel_intelligence.ExtractionRun",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="extracted_contacts",
    )
    evidence_text = models.TextField(blank=True)
    confidence = models.FloatField(default=0.0)

    class Meta:
        db_table = "contacts_advertisement_contact"
        constraints = [
            models.UniqueConstraint(
                fields=["advertisement", "contact"],
                name="uq_advertisement_contact",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.contact} <- {self.advertisement_id}"
