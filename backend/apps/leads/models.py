from django.db import models

from apps.advertisements.models import Advertisement
from apps.core.models import TenantScopedModel
from apps.hotels.models import HotelProfile
from apps.route_intelligence.models import DateMatchStatus, TargetCityStopType
from apps.travel_intelligence.models import AccommodationStatus, TripPackage


class PriorityTier(models.TextChoices):
    HIGH_PRIORITY = "HIGH_PRIORITY", "High Priority"
    QUALIFIED = "QUALIFIED", "Qualified"
    POTENTIAL = "POTENTIAL", "Potential"
    LOW_RELEVANCE = "LOW_RELEVANCE", "Low Relevance"


class LeadCRMStatus(models.TextChoices):
    NEW = "NEW", "New"
    REVIEWED = "REVIEWED", "Reviewed"
    CONTACTED = "CONTACTED", "Contacted"
    INTERESTED = "INTERESTED", "Interested"
    NEGOTIATION = "NEGOTIATION", "Negotiation"
    BOOKING_CONFIRMED = "BOOKING_CONFIRMED", "Booking Confirmed"
    NOT_INTERESTED = "NOT_INTERESTED", "Not Interested"
    INVALID = "INVALID", "Invalid"


class DuplicateResolutionStatus(models.TextChoices):
    AUTO_CLUSTERED = "AUTO_CLUSTERED", "Auto Clustered"
    MERGED = "MERGED", "Merged"
    REVIEWED = "REVIEWED", "Reviewed"
    SEPARATE = "SEPARATE", "Marked Separate"


class DuplicateGroup(TenantScopedModel):
    """Groups cross-source LeadMatch records representing the same underlying tour."""

    hotel = models.ForeignKey(
        HotelProfile,
        on_delete=models.CASCADE,
        related_name="duplicate_groups",
    )
    group_fingerprint = models.CharField(max_length=64, db_index=True)
    primary_lead = models.ForeignKey(
        "leads.LeadMatch",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
    )
    resolution_status = models.CharField(
        max_length=24,
        choices=DuplicateResolutionStatus.choices,
        default=DuplicateResolutionStatus.AUTO_CLUSTERED,
    )

    class Meta:
        db_table = "leads_duplicate_group"
        constraints = [
            models.UniqueConstraint(
                fields=["hotel", "group_fingerprint"],
                name="uq_dup_group_hotel_fp",
            ),
        ]

    def __str__(self) -> str:
        return f"DuplicateGroup({self.hotel.name}: {self.group_fingerprint[:10]})"


class LeadMatch(TenantScopedModel):
    """Hotel-specific qualified lead connecting a reusable Advertisement to a HotelProfile."""

    hotel = models.ForeignKey(
        HotelProfile,
        on_delete=models.CASCADE,
        related_name="leads",
    )
    advertisement = models.ForeignKey(
        Advertisement,
        on_delete=models.CASCADE,
        related_name="lead_matches",
    )
    trip_package = models.ForeignKey(
        TripPackage,
        on_delete=models.CASCADE,
        related_name="lead_matches",
    )
    duplicate_group = models.ForeignKey(
        DuplicateGroup,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="leads",
    )
    is_duplicate_secondary = models.BooleanField(default=False, db_index=True)

    target_city = models.CharField(max_length=120)
    target_city_in_route = models.BooleanField(default=False)
    target_city_stop_type = models.CharField(
        max_length=32,
        choices=TargetCityStopType.choices,
        default=TargetCityStopType.UNKNOWN,
        db_index=True,
    )
    route_evidence = models.TextField(blank=True)

    date_match_status = models.CharField(
        max_length=24,
        choices=DateMatchStatus.choices,
        default=DateMatchStatus.UNKNOWN,
        db_index=True,
    )
    estimated_arrival_date = models.DateField(null=True, blank=True)
    estimated_departure_date = models.DateField(null=True, blank=True)
    date_evidence = models.TextField(blank=True)

    overnight_classification = models.CharField(
        max_length=24,
        choices=AccommodationStatus.choices,
        default=AccommodationStatus.UNKNOWN,
        db_index=True,
    )
    overnight_evidence = models.TextField(blank=True)

    total_score = models.PositiveIntegerField(default=0, db_index=True)
    priority_tier = models.CharField(
        max_length=24,
        choices=PriorityTier.choices,
        default=PriorityTier.LOW_RELEVANCE,
        db_index=True,
    )

    crm_status = models.CharField(
        max_length=24,
        choices=LeadCRMStatus.choices,
        default=LeadCRMStatus.NEW,
        db_index=True,
    )
    booking_value = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)

    class Meta:
        db_table = "leads_lead_match"
        ordering = ["-total_score", "-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["hotel", "advertisement"],
                name="uq_lead_match_hotel_ad",
            ),
        ]
        indexes = [
            models.Index(fields=["organization", "hotel", "crm_status", "-total_score"]),
            models.Index(fields=["hotel", "priority_tier", "-total_score"]),
        ]

    def __str__(self) -> str:
        return f"LeadMatch({self.hotel.name} <- {self.trip_package.package_name} [{self.total_score}])"
