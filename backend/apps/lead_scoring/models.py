from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models import Q

from apps.core.models import TenantScopedModel
from apps.hotels.models import HotelProfile


class ScoreComponentKey(models.TextChoices):
    CITY_INCLUSION = "CITY_INCLUSION", "Explicit Target City Inclusion"
    DATE_OVERLAP = "DATE_OVERLAP", "Travel Date Overlap"
    OVERNIGHT_STAY = "OVERNIGHT_STAY", "Overnight Accommodation Opportunity"
    GROUP_SIZE = "GROUP_SIZE", "Group Size Compatibility"
    CONTACT_INFO = "CONTACT_INFO", "Public Business Contact Information"
    FRESHNESS = "FRESHNESS", "Advertisement Freshness"
    CONFIDENCE = "CONFIDENCE", "Extraction Confidence"


class LeadScoringConfig(TenantScopedModel):
    """Database-configurable scoring weights and priority thresholds."""

    hotel = models.OneToOneField(
        HotelProfile,
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="scoring_config",
    )
    weight_city_inclusion = models.PositiveIntegerField(default=25)
    weight_date_overlap = models.PositiveIntegerField(default=15)
    weight_overnight_stay = models.PositiveIntegerField(default=20)
    weight_group_size = models.PositiveIntegerField(default=15)
    weight_contact_info = models.PositiveIntegerField(default=10)
    weight_freshness = models.PositiveIntegerField(default=10)
    weight_confidence = models.PositiveIntegerField(default=5)

    high_priority_min = models.PositiveIntegerField(
        default=80, validators=[MinValueValidator(1), MaxValueValidator(100)]
    )
    qualified_min = models.PositiveIntegerField(
        default=60, validators=[MinValueValidator(1), MaxValueValidator(100)]
    )
    potential_min = models.PositiveIntegerField(
        default=40, validators=[MinValueValidator(1), MaxValueValidator(100)]
    )
    is_active = models.BooleanField(default=True)

    class Meta:
        db_table = "lead_scoring_config"
        constraints = [
            models.UniqueConstraint(
                fields=["organization"],
                condition=Q(hotel__isnull=True),
                name="uq_scoring_cfg_org_default",
            ),
        ]

    @property
    def total_max_points(self) -> int:
        return (
            self.weight_city_inclusion
            + self.weight_date_overlap
            + self.weight_overnight_stay
            + self.weight_group_size
            + self.weight_contact_info
            + self.weight_freshness
            + self.weight_confidence
        )

    def __str__(self) -> str:
        scope = self.hotel.name if self.hotel else f"{self.organization.name} (Default)"
        return f"ScoringConfig({scope})"


class LeadScoreReason(TenantScopedModel):
    """Itemized explainable score component linked to a LeadMatch."""

    lead_match = models.ForeignKey(
        "leads.LeadMatch",
        on_delete=models.CASCADE,
        related_name="score_reasons",
    )
    component_key = models.CharField(
        max_length=32,
        choices=ScoreComponentKey.choices,
    )
    points_awarded = models.PositiveIntegerField()
    max_points = models.PositiveIntegerField()
    explanation = models.TextField()
    evidence_refs = models.JSONField(default=list)

    class Meta:
        db_table = "lead_scoring_reason"
        ordering = ["-max_points", "component_key"]
        constraints = [
            models.UniqueConstraint(
                fields=["lead_match", "component_key"],
                name="uq_score_reason_lead_component",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.component_key}: {self.points_awarded}/{self.max_points}"
