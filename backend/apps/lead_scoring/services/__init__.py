from dataclasses import dataclass
from typing import Any

from django.db import transaction
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from apps.contacts.models import AdvertisementContact, ContactMethodType
from apps.hotels.models import HotelProfile
from apps.lead_scoring.models import LeadScoringConfig, ScoreComponentKey
from apps.organizations.models import Organization
from apps.route_intelligence.models import DateMatchStatus, TargetCityStopType
from apps.route_intelligence.services import HotelIntelligenceEvaluation
from apps.travel_intelligence.models import (
    AccommodationStatus,
    EvidenceValidationStatus,
    TripPackage,
)


@dataclass(frozen=True)
class ComponentScoreResult:
    component_key: str
    points_awarded: int
    max_points: int
    explanation: str
    evidence_refs: list[str]


@dataclass(frozen=True)
class ScoringBreakdown:
    total_score: int
    priority_tier: str
    components: list[ComponentScoreResult]


@transaction.atomic
def get_effective_scoring_config(
    *,
    organization: Organization,
    hotel: HotelProfile | None = None,
) -> LeadScoringConfig:
    """Resolve hotel-specific scoring weights, falling back to org default."""
    if hotel is not None:
        hotel_cfg = LeadScoringConfig.objects.filter(
            organization=organization, hotel=hotel, is_active=True
        ).first()
        if hotel_cfg is not None:
            return hotel_cfg

    org_cfg, _ = LeadScoringConfig.objects.get_or_create(
        organization=organization,
        hotel=None,
        defaults={"is_active": True},
    )
    return org_cfg


@transaction.atomic
def upsert_scoring_config(
    *,
    organization: Organization,
    hotel: HotelProfile | None = None,
    **fields: Any,
) -> LeadScoringConfig:
    """Create or update database-driven scoring weights and tier thresholds."""
    cfg = LeadScoringConfig.objects.filter(organization=organization, hotel=hotel).first()
    if cfg is None:
        cfg = LeadScoringConfig(organization=organization, hotel=hotel)

    for key in (
        "weight_city_inclusion",
        "weight_date_overlap",
        "weight_overnight_stay",
        "weight_group_size",
        "weight_contact_info",
        "weight_freshness",
        "weight_confidence",
        "high_priority_min",
        "qualified_min",
        "potential_min",
        "is_active",
    ):
        if key in fields and fields[key] is not None:
            setattr(cfg, key, fields[key])

    if cfg.total_max_points <= 0:
        raise ValidationError({"weights": ["Total scoring weights must be greater than zero."]})
    if not (cfg.potential_min <= cfg.qualified_min <= cfg.high_priority_min):
        raise ValidationError(
            {
                "thresholds": [
                    "Tier thresholds must satisfy potential_min <= qualified_min <= high_priority_min."
                ]
            }
        )
    cfg.save()
    return cfg


def _scale(weight: int, ratio: float) -> int:
    return round(weight * max(0.0, min(1.0, ratio)))


def calculate_lead_score(
    *,
    hotel: HotelProfile,
    trip_package: TripPackage,
    evaluation: HotelIntelligenceEvaluation,
    config: LeadScoringConfig,
) -> ScoringBreakdown:
    """Calculate an explainable, database-weighted relevance score (0-100)."""
    from apps.leads.models import PriorityTier

    ad = trip_package.advertisement_version.advertisement
    search_cfg = getattr(hotel, "search_configuration", None)

    # 1. Target city inclusion
    city_ratios = {
        TargetCityStopType.EXPLICIT_STOP: 1.0,
        TargetCityStopType.EXPLICITLY_TRAVEL_THROUGH: 0.60,
        TargetCityStopType.GEOGRAPHICALLY_POSSIBLE: 0.25,
        TargetCityStopType.NOT_INCLUDED: 0.0,
        TargetCityStopType.UNKNOWN: 0.0,
    }
    c_ratio = city_ratios.get(evaluation.target_city_stop_type, 0.0)
    c_pts = _scale(config.weight_city_inclusion, c_ratio)

    # 2. Travel date overlap
    date_ratios = {
        DateMatchStatus.EXACT_MATCH: 1.0,
        DateMatchStatus.RANGE_OVERLAP: 0.80,
        DateMatchStatus.PARTIAL_DATE: 0.55,
        DateMatchStatus.UNKNOWN: 0.20,
        DateMatchStatus.NO_OVERLAP: 0.0,
    }
    d_ratio = date_ratios.get(evaluation.date_match_status, 0.0)
    d_pts = _scale(config.weight_date_overlap, d_ratio)

    # 3. Overnight accommodation opportunity
    overnight_ratios = {
        AccommodationStatus.CONFIRMED_OVERNIGHT: 1.0,
        AccommodationStatus.POSSIBLE_OVERNIGHT: 0.60,
        AccommodationStatus.UNKNOWN: 0.20,
        AccommodationStatus.NO_OVERNIGHT: 0.0,
    }
    o_ratio = overnight_ratios.get(evaluation.overnight_classification, 0.0)
    o_pts = _scale(config.weight_overnight_stay, o_ratio)

    # 4. Group size compatibility
    g_size = trip_package.group_size
    if g_size is None:
        g_ratio = 0.20
        g_expl = "Group size not stated in advertisement."
    else:
        min_g = search_cfg.min_group_size if search_cfg else 1
        max_g = search_cfg.max_group_size if search_cfg else hotel.max_group_capacity
        if min_g <= g_size <= min(max_g, hotel.max_group_capacity):
            g_ratio = 1.0
            g_expl = (
                f"Group size ({g_size}) fits hotel preferences ({min_g}-{max_g}) "
                f"and capacity ({hotel.max_group_capacity})."
            )
        elif g_size <= hotel.max_group_capacity:
            g_ratio = 0.60
            g_expl = (
                f"Group size ({g_size}) is outside preferred range ({min_g}-{max_g}) "
                f"but within hotel capacity ({hotel.max_group_capacity})."
            )
        else:
            g_ratio = 0.30
            g_expl = (
                f"Group size ({g_size}) exceeds hotel max group capacity ({hotel.max_group_capacity}); "
                "partial or split accommodation possible."
            )
    g_pts = _scale(config.weight_group_size, g_ratio)

    # 5. Public business contact information
    ad_contacts = list(
        AdvertisementContact.objects.filter(advertisement=ad)
        .select_related("contact")
        .prefetch_related("contact__methods")
    )
    has_direct_phone_or_wa = False
    has_email = False
    has_any_identity = False
    contact_refs: list[str] = []
    for ac in ad_contacts:
        if ac.contact.company_name or ac.contact.contact_person or ac.contact.website:
            has_any_identity = True
        for method in ac.contact.methods.all():
            if not method.is_valid:
                continue
            if method.method_type in {ContactMethodType.PHONE, ContactMethodType.WHATSAPP}:
                has_direct_phone_or_wa = True
                contact_refs.append(f"{method.method_type}:{method.normalized_value}")
            elif method.method_type == ContactMethodType.EMAIL:
                has_email = True
                contact_refs.append(f"EMAIL:{method.normalized_value}")
            elif method.method_type in {ContactMethodType.WEBSITE, ContactMethodType.SOCIAL}:
                has_any_identity = True

    if has_direct_phone_or_wa and has_email:
        ct_ratio = 1.0
        ct_expl = "Verified public business phone/WhatsApp and email extracted."
    elif has_direct_phone_or_wa or has_email:
        ct_ratio = 0.80
        ct_expl = "Direct public business phone/WhatsApp or email extracted."
    elif has_any_identity:
        ct_ratio = 0.40
        ct_expl = "Business name/website found, but direct phone/email is missing."
    else:
        ct_ratio = 0.0
        ct_expl = "No public business contact details found in advertisement."
    ct_pts = _scale(config.weight_contact_info, ct_ratio)

    # 6. Advertisement freshness
    ref_dt = ad.published_at or ad.last_collected_at or ad.created_at
    age_days = max(0, (timezone.now() - ref_dt).days)
    if age_days <= 7:
        f_ratio = 1.0
    elif age_days <= 30:
        f_ratio = 0.70
    elif age_days <= 90:
        f_ratio = 0.40
    else:
        f_ratio = 0.20
    f_pts = _scale(config.weight_freshness, f_ratio)
    f_expl = f"Advertisement reference age is {age_days} day(s)."

    # 7. Extraction confidence
    evidences = list(trip_package.extraction_run.field_evidences.all())
    if evidences:
        verified = [
            e.confidence
            for e in evidences
            if e.validation_status == EvidenceValidationStatus.VERIFIED
        ]
        avg_conf = sum(verified) / len(evidences)
    else:
        avg_conf = 0.60 if (trip_package.origin_city or trip_package.destination_city) else 0.30
    conf_ratio = 1.0 if avg_conf >= 0.85 else avg_conf
    conf_pts = _scale(config.weight_confidence, conf_ratio)
    conf_expl = f"Grounded extraction confidence score: {avg_conf:.2f}."

    components = [
        ComponentScoreResult(
            component_key=ScoreComponentKey.CITY_INCLUSION,
            points_awarded=c_pts,
            max_points=config.weight_city_inclusion,
            explanation=evaluation.route_evidence,
            evidence_refs=[ad.canonical_url],
        ),
        ComponentScoreResult(
            component_key=ScoreComponentKey.DATE_OVERLAP,
            points_awarded=d_pts,
            max_points=config.weight_date_overlap,
            explanation=evaluation.date_evidence,
            evidence_refs=[ad.canonical_url],
        ),
        ComponentScoreResult(
            component_key=ScoreComponentKey.OVERNIGHT_STAY,
            points_awarded=o_pts,
            max_points=config.weight_overnight_stay,
            explanation=evaluation.overnight_evidence,
            evidence_refs=[ad.canonical_url],
        ),
        ComponentScoreResult(
            component_key=ScoreComponentKey.GROUP_SIZE,
            points_awarded=g_pts,
            max_points=config.weight_group_size,
            explanation=g_expl,
            evidence_refs=[],
        ),
        ComponentScoreResult(
            component_key=ScoreComponentKey.CONTACT_INFO,
            points_awarded=ct_pts,
            max_points=config.weight_contact_info,
            explanation=ct_expl,
            evidence_refs=contact_refs,
        ),
        ComponentScoreResult(
            component_key=ScoreComponentKey.FRESHNESS,
            points_awarded=f_pts,
            max_points=config.weight_freshness,
            explanation=f_expl,
            evidence_refs=[],
        ),
        ComponentScoreResult(
            component_key=ScoreComponentKey.CONFIDENCE,
            points_awarded=conf_pts,
            max_points=config.weight_confidence,
            explanation=conf_expl,
            evidence_refs=[],
        ),
    ]

    raw_total = sum(c.points_awarded for c in components)
    max_total = config.total_max_points
    normalized_total = round((raw_total / max_total) * 100) if max_total != 100 else raw_total
    normalized_total = max(0, min(100, normalized_total))

    if normalized_total >= config.high_priority_min:
        tier = PriorityTier.HIGH_PRIORITY
    elif normalized_total >= config.qualified_min:
        tier = PriorityTier.QUALIFIED
    elif normalized_total >= config.potential_min:
        tier = PriorityTier.POTENTIAL
    else:
        tier = PriorityTier.LOW_RELEVANCE

    return ScoringBreakdown(
        total_score=normalized_total,
        priority_tier=tier,
        components=components,
    )
