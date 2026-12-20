from django.db import models

from apps.core.models import BaseModel
from apps.travel_intelligence.models import TripPackage


class StopRole(models.TextChoices):
    ORIGIN = "ORIGIN", "Origin"
    INTERMEDIATE = "INTERMEDIATE", "Intermediate Stop"
    DESTINATION = "DESTINATION", "Destination"
    TRANSIT_THROUGH = "TRANSIT_THROUGH", "Transit / Travel Through"


class TargetCityStopType(models.TextChoices):
    EXPLICIT_STOP = "EXPLICIT_STOP", "Explicit Stop"
    EXPLICITLY_TRAVEL_THROUGH = "EXPLICITLY_TRAVEL_THROUGH", "Explicitly Travel Through"
    GEOGRAPHICALLY_POSSIBLE = "GEOGRAPHICALLY_POSSIBLE", "Geographically Possible"
    NOT_INCLUDED = "NOT_INCLUDED", "Not Included"
    UNKNOWN = "UNKNOWN", "Unknown"


class DateMatchStatus(models.TextChoices):
    EXACT_MATCH = "EXACT_MATCH", "Exact Match"
    RANGE_OVERLAP = "RANGE_OVERLAP", "Date Range Overlap"
    PARTIAL_DATE = "PARTIAL_DATE", "Partial Date"
    NO_OVERLAP = "NO_OVERLAP", "No Overlap"
    UNKNOWN = "UNKNOWN", "Unknown"


class CityAlias(BaseModel):
    """Reference catalog mapping English, Hindi, and variant city names to canonical cities."""

    canonical_city = models.CharField(max_length=120, db_index=True)
    alias_name = models.CharField(max_length=150, db_index=True)
    state = models.CharField(max_length=120, db_index=True)
    country = models.CharField(max_length=100, default="India")
    latitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    longitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)

    class Meta:
        db_table = "route_intelligence_city_alias"
        ordering = ["canonical_city", "alias_name"]
        constraints = [
            models.UniqueConstraint(
                fields=["alias_name", "state", "country"],
                name="uq_city_alias_name_state_country",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.alias_name} -> {self.canonical_city} ({self.state})"


class RouteStop(BaseModel):
    """Normalized city stop along a TripPackage's advertised route."""

    trip_package = models.ForeignKey(
        TripPackage,
        on_delete=models.CASCADE,
        related_name="route_stops",
    )
    sequence_order = models.PositiveIntegerField()
    raw_city_name = models.CharField(max_length=150)
    normalized_city = models.CharField(max_length=120, db_index=True)
    state = models.CharField(max_length=120, blank=True)
    country = models.CharField(max_length=100, default="India")
    stop_role = models.CharField(
        max_length=24,
        choices=StopRole.choices,
        default=StopRole.INTERMEDIATE,
    )

    class Meta:
        db_table = "route_intelligence_route_stop"
        ordering = ["sequence_order"]
        constraints = [
            models.UniqueConstraint(
                fields=["trip_package", "sequence_order"],
                name="uq_route_stop_pkg_seq",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.sequence_order}. {self.normalized_city} ({self.stop_role})"
