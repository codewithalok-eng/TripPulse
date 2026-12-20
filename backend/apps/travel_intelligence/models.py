from decimal import Decimal

from django.db import models

from apps.advertisements.models import AdvertisementVersion
from apps.core.models import BaseModel


class ExtractionStatus(models.TextChoices):
    PENDING = "PENDING", "Pending"
    SUCCEEDED = "SUCCEEDED", "Succeeded"
    PARTIAL_VERIFICATION = "PARTIAL_VERIFICATION", "Partial Verification"
    FAILED = "FAILED", "Failed"


class AccommodationStatus(models.TextChoices):
    CONFIRMED_OVERNIGHT = "CONFIRMED_OVERNIGHT", "Confirmed Overnight"
    POSSIBLE_OVERNIGHT = "POSSIBLE_OVERNIGHT", "Possible Overnight"
    NO_OVERNIGHT = "NO_OVERNIGHT", "No Overnight"
    UNKNOWN = "UNKNOWN", "Unknown"


class EvidenceValidationStatus(models.TextChoices):
    VERIFIED = "VERIFIED", "Verified in Source"
    UNVERIFIED_SNIPPET = "UNVERIFIED_SNIPPET", "Evidence Snippet Not Grounded"
    INVALID_FORMAT = "INVALID_FORMAT", "Invalid Format"
    MISSING = "MISSING", "Missing"


class ExtractionRun(BaseModel):
    """Traceable LLM extraction execution record for an AdvertisementVersion."""

    advertisement_version = models.ForeignKey(
        AdvertisementVersion,
        on_delete=models.CASCADE,
        related_name="extraction_runs",
    )
    provider_name = models.CharField(max_length=64)
    model_name = models.CharField(max_length=100)
    prompt_version = models.CharField(max_length=32, default="v1")
    status = models.CharField(
        max_length=28,
        choices=ExtractionStatus.choices,
        default=ExtractionStatus.PENDING,
        db_index=True,
    )
    input_tokens = models.PositiveIntegerField(default=0)
    output_tokens = models.PositiveIntegerField(default=0)
    estimated_cost_usd = models.DecimalField(
        max_digits=10,
        decimal_places=6,
        default=Decimal("0.000000"),
    )
    raw_structured_output = models.JSONField(default=dict)
    error_message = models.TextField(blank=True)
    executed_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "travel_intelligence_extraction_run"
        ordering = ["-executed_at", "-created_at"]
        indexes = [
            models.Index(fields=["advertisement_version", "prompt_version", "status"]),
        ]

    def __str__(self) -> str:
        return f"ExtractionRun({self.advertisement_version_id}, {self.prompt_version}, {self.status})"


class TripPackage(BaseModel):
    """Structured travel package extracted from an AdvertisementVersion."""

    advertisement_version = models.ForeignKey(
        AdvertisementVersion,
        on_delete=models.CASCADE,
        related_name="trip_packages",
    )
    extraction_run = models.OneToOneField(
        ExtractionRun,
        on_delete=models.CASCADE,
        related_name="trip_package",
    )
    package_name = models.CharField(max_length=300, blank=True)
    origin_city = models.CharField(max_length=120, blank=True, default="")
    destination_city = models.CharField(max_length=120, blank=True, default="")
    advertised_route = models.JSONField(default=list)
    departure_date = models.DateField(null=True, blank=True)
    return_date = models.DateField(null=True, blank=True)
    duration_days = models.PositiveIntegerField(null=True, blank=True)
    duration_nights = models.PositiveIntegerField(null=True, blank=True)
    group_size = models.PositiveIntegerField(null=True, blank=True)
    package_price = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    currency = models.CharField(max_length=10, blank=True)
    transport_details = models.CharField(max_length=300, blank=True)

    class Meta:
        db_table = "travel_intelligence_trip_package"
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return self.package_name or f"{self.origin_city or '?'} -> {self.destination_city or '?'}"


class ItineraryDay(BaseModel):
    """Day-wise movement/sightseeing entry extracted from an itinerary."""

    trip_package = models.ForeignKey(
        TripPackage,
        on_delete=models.CASCADE,
        related_name="itinerary_days",
    )
    day_number = models.PositiveIntegerField()
    calendar_date = models.DateField(null=True, blank=True)
    from_city = models.CharField(max_length=120, blank=True)
    to_city = models.CharField(max_length=120, blank=True)
    summary = models.TextField(blank=True)

    class Meta:
        db_table = "travel_intelligence_itinerary_day"
        ordering = ["day_number"]


class ItineraryNight(BaseModel):
    """Night-wise overnight accommodation entry extracted from an itinerary."""

    trip_package = models.ForeignKey(
        TripPackage,
        on_delete=models.CASCADE,
        related_name="itinerary_nights",
    )
    night_number = models.PositiveIntegerField()
    city_name = models.CharField(max_length=120, blank=True)
    accommodation_status = models.CharField(
        max_length=24,
        choices=AccommodationStatus.choices,
        default=AccommodationStatus.UNKNOWN,
    )
    evidence_text = models.TextField(blank=True)

    class Meta:
        db_table = "travel_intelligence_itinerary_night"
        ordering = ["night_number"]


class ExtractedFieldEvidence(BaseModel):
    """Per-field provenance, verbatim evidence snippet, and grounding validation."""

    extraction_run = models.ForeignKey(
        ExtractionRun,
        on_delete=models.CASCADE,
        related_name="field_evidences",
    )
    field_name = models.CharField(max_length=100, db_index=True)
    extracted_value = models.TextField(blank=True)
    evidence_text = models.TextField(blank=True)
    source_url = models.URLField(max_length=1000)
    confidence = models.FloatField(default=0.0)
    validation_status = models.CharField(
        max_length=24,
        choices=EvidenceValidationStatus.choices,
        default=EvidenceValidationStatus.VERIFIED,
    )
    extracted_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "travel_intelligence_field_evidence"
        ordering = ["field_name"]
