import hashlib
from uuid import UUID

from django.db import transaction
from rapidfuzz import fuzz

from apps.hotels.models import HotelProfile
from apps.hotels.selectors import get_hotel_for_organization
from apps.lead_scoring.models import LeadScoreReason
from apps.lead_scoring.services import calculate_lead_score, get_effective_scoring_config
from apps.leads.models import DuplicateGroup, DuplicateResolutionStatus, LeadMatch
from apps.organizations.models import Organization
from apps.route_intelligence.models import TargetCityStopType
from apps.route_intelligence.services import evaluate_trip_package_for_hotel
from apps.route_intelligence.services.city_matcher import resolve_city_alias
from apps.search.models import SearchResult
from apps.travel_intelligence.models import ExtractionRun, TripPackage


def _compute_lead_fingerprint(
    *,
    hotel: HotelProfile,
    trip_package: TripPackage,
) -> str:
    origin = resolve_city_alias(trip_package.origin_city).canonical_city.lower()
    dest = resolve_city_alias(trip_package.destination_city).canonical_city.lower()
    dep = str(trip_package.departure_date or "undated")
    ad = trip_package.advertisement_version.advertisement

    # Use primary contact method or company name as identity anchor when present
    first_contact = ad.ad_contacts.select_related("contact").prefetch_related("contact__methods").first()
    identity = ""
    if first_contact is not None:
        methods = list(first_contact.contact.methods.filter(is_valid=True).order_by("method_type"))
        identity = (
            methods[0].normalized_value
            if methods
            else first_contact.contact.company_name.lower().strip()
        )
    if not identity:
        identity = (trip_package.package_name or "").lower().strip()

    raw = f"{hotel.id}|{origin}|{dest}|{dep}|{identity}".encode()
    return hashlib.sha256(raw).hexdigest()


def _refresh_duplicate_group_primary(group: DuplicateGroup) -> None:
    members = list(group.leads.order_by("-total_score", "created_at"))
    if not members:
        return
    primary = members[0]
    if group.primary_lead_id != primary.id:
        group.primary_lead = primary
        group.save(update_fields=["primary_lead", "updated_at"])
    for idx, member in enumerate(members):
        should_be_secondary = idx > 0
        if member.is_duplicate_secondary != should_be_secondary:
            member.is_duplicate_secondary = should_be_secondary
            member.save(update_fields=["is_duplicate_secondary", "updated_at"])


@transaction.atomic
def cluster_duplicate_lead(*, lead_match: LeadMatch) -> DuplicateGroup | None:
    """
    Detect cross-source duplicate advertisements for the same tour & hotel
    and group them cleanly while preserving the highest-scoring primary lead.
    """
    pkg = lead_match.trip_package
    hotel = lead_match.hotel
    fp = _compute_lead_fingerprint(hotel=hotel, trip_package=pkg)

    group = DuplicateGroup.objects.filter(hotel=hotel, group_fingerprint=fp).first()
    if group is None:
        # Also look for near-duplicate packages on the same departure date & origin/destination
        origin_norm = resolve_city_alias(pkg.origin_city).canonical_city.lower()
        dest_norm = resolve_city_alias(pkg.destination_city).canonical_city.lower()
        candidates = (
            LeadMatch.objects.filter(
                hotel=hotel,
                trip_package__departure_date=pkg.departure_date,
            )
            .exclude(id=lead_match.id)
            .select_related("trip_package", "duplicate_group")
        )
        for cand in candidates:
            c_orig = resolve_city_alias(cand.trip_package.origin_city).canonical_city.lower()
            c_dest = resolve_city_alias(cand.trip_package.destination_city).canonical_city.lower()
            if c_orig != origin_norm or c_dest != dest_norm:
                continue
            title_sim = fuzz.token_sort_ratio(
                (pkg.package_name or "").lower(),
                (cand.trip_package.package_name or "").lower(),
            )
            if title_sim >= 85:
                group = cand.duplicate_group
                if group is None:
                    cand_fp = _compute_lead_fingerprint(hotel=hotel, trip_package=cand.trip_package)
                    group, _ = DuplicateGroup.objects.get_or_create(
                        hotel=hotel,
                        group_fingerprint=cand_fp,
                        defaults={
                            "organization": hotel.organization,
                            "primary_lead": cand,
                            "resolution_status": DuplicateResolutionStatus.AUTO_CLUSTERED,
                        },
                    )
                    cand.duplicate_group = group
                    cand.save(update_fields=["duplicate_group", "updated_at"])
                break

    if group is None:
        group = DuplicateGroup.objects.create(
            organization=hotel.organization,
            hotel=hotel,
            group_fingerprint=fp,
            primary_lead=lead_match,
            resolution_status=DuplicateResolutionStatus.AUTO_CLUSTERED,
        )

    if lead_match.duplicate_group_id != group.id:
        lead_match.duplicate_group = group
        lead_match.save(update_fields=["duplicate_group", "updated_at"])

    _refresh_duplicate_group_primary(group)
    return group


@transaction.atomic
def generate_lead_for_hotel_and_package(
    *,
    hotel: HotelProfile,
    trip_package: TripPackage,
) -> LeadMatch | None:
    """
    Evaluate a TripPackage against a HotelProfile, score it explainably,
    persist LeadMatch + LeadScoreReason rows, and cluster duplicates.
    """
    evaluation = evaluate_trip_package_for_hotel(trip_package=trip_package, hotel=hotel)
    config = get_effective_scoring_config(organization=hotel.organization, hotel=hotel)
    breakdown = calculate_lead_score(
        hotel=hotel,
        trip_package=trip_package,
        evaluation=evaluation,
        config=config,
    )

    # Filter out completely irrelevant ads (neither in route/corridor nor scoring >= 25)
    is_potentially_relevant = (
        evaluation.target_city_in_route
        or evaluation.target_city_stop_type == TargetCityStopType.GEOGRAPHICALLY_POSSIBLE
        or breakdown.total_score >= 25
    )
    if not is_potentially_relevant:
        return None

    ad = trip_package.advertisement_version.advertisement
    lead, created = LeadMatch.objects.update_or_create(
        hotel=hotel,
        advertisement=ad,
        defaults={
            "organization": hotel.organization,
            "trip_package": trip_package,
            "target_city": evaluation.target_city,
            "target_city_in_route": evaluation.target_city_in_route,
            "target_city_stop_type": evaluation.target_city_stop_type,
            "route_evidence": evaluation.route_evidence,
            "date_match_status": evaluation.date_match_status,
            "estimated_arrival_date": evaluation.estimated_arrival_date,
            "estimated_departure_date": evaluation.estimated_departure_date,
            "date_evidence": evaluation.date_evidence,
            "overnight_classification": evaluation.overnight_classification,
            "overnight_evidence": evaluation.overnight_evidence,
            "total_score": breakdown.total_score,
            "priority_tier": breakdown.priority_tier,
        },
    )

    LeadScoreReason.objects.filter(lead_match=lead).delete()
    LeadScoreReason.objects.bulk_create(
        [
            LeadScoreReason(
                organization=hotel.organization,
                lead_match=lead,
                component_key=comp.component_key,
                points_awarded=comp.points_awarded,
                max_points=comp.max_points,
                explanation=comp.explanation,
                evidence_refs=comp.evidence_refs,
            )
            for comp in breakdown.components
        ]
    )

    cluster_duplicate_lead(lead_match=lead)
    if created:
        from apps.notifications.services import notify_high_priority_lead

        notify_high_priority_lead(lead_match=lead)
    return lead


def generate_leads_for_extraction_run(*, extraction_run_id: UUID | str) -> list[LeadMatch]:
    """Generate/update hotel-specific LeadMatch records for all hotels that discovered the ad."""
    run = (
        ExtractionRun.objects.select_related(
            "advertisement_version__advertisement",
            "trip_package",
        )
        .filter(id=extraction_run_id)
        .first()
    )
    if run is None or not hasattr(run, "trip_package"):
        return []

    ad = run.advertisement_version.advertisement
    hotel_ids = (
        SearchResult.objects.filter(
            advertisement=ad,
            search_job__hotel__is_active=True,
        )
        .values_list("search_job__hotel_id", flat=True)
        .distinct()
    )
    hotels = HotelProfile.objects.filter(id__in=hotel_ids).select_related(
        "organization", "search_configuration"
    )

    created_or_updated: list[LeadMatch] = []
    for hotel in hotels:
        lead = generate_lead_for_hotel_and_package(
            hotel=hotel,
            trip_package=run.trip_package,
        )
        if lead is not None:
            created_or_updated.append(lead)
    return created_or_updated


def rescore_leads_for_hotel(*, organization: Organization, hotel_id: UUID) -> int:
    """Recalculate lead scores for a hotel using its latest active LeadScoringConfig."""
    hotel = get_hotel_for_organization(organization=organization, hotel_id=hotel_id)
    leads = (
        LeadMatch.objects.for_organization(organization.id)
        .filter(hotel=hotel)
        .select_related("trip_package", "trip_package__advertisement_version__advertisement")
    )
    count = 0
    for lead in leads:
        generate_lead_for_hotel_and_package(hotel=hotel, trip_package=lead.trip_package)
        count += 1
    return count
