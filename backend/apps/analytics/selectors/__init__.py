from datetime import date, timedelta
from decimal import Decimal
from typing import Any
from uuid import UUID

from django.db.models import Count, Q, Sum
from django.db.models.functions import TruncDate
from django.utils import timezone

from apps.contacts.models import ContactMethodType
from apps.hotels.models import HotelProfile
from apps.leads.models import LeadCRMStatus, LeadMatch, PriorityTier
from apps.organizations.models import Organization
from apps.search.models import SearchResult
from apps.travel_intelligence.models import AccommodationStatus


def _compute_metrics_from_qs(
    *,
    organization: Organization,
    leads_qs: Any,
    search_results_qs: Any,
) -> dict[str, Any]:
    total_ads = search_results_qs.values("advertisement_id").distinct().count()
    relevant_ads = leads_qs.values("advertisement_id").distinct().count()

    agg = leads_qs.aggregate(
        total_leads=Count("id"),
        qualified_leads=Count(
            "id",
            filter=Q(priority_tier__in=[PriorityTier.HIGH_PRIORITY, PriorityTier.QUALIFIED]),
        ),
        high_priority_leads=Count("id", filter=Q(priority_tier=PriorityTier.HIGH_PRIORITY)),
        potential_overnight_stays=Count(
            "id", filter=Q(overnight_classification=AccommodationStatus.POSSIBLE_OVERNIGHT)
        ),
        confirmed_overnight_stays=Count(
            "id", filter=Q(overnight_classification=AccommodationStatus.CONFIRMED_OVERNIGHT)
        ),
        confirmed_bookings=Count("id", filter=Q(crm_status=LeadCRMStatus.BOOKING_CONFIRMED)),
        total_booking_value=Sum(
            "booking_value", filter=Q(crm_status=LeadCRMStatus.BOOKING_CONFIRMED)
        ),
    )

    leads_with_phone = (
        leads_qs.filter(
            advertisement__ad_contacts__contact__methods__method_type__in=[
                ContactMethodType.PHONE,
                ContactMethodType.WHATSAPP,
            ],
            advertisement__ad_contacts__contact__methods__is_valid=True,
        )
        .values("id")
        .distinct()
        .count()
    )

    leads_with_email = (
        leads_qs.filter(
            advertisement__ad_contacts__contact__methods__method_type=ContactMethodType.EMAIL,
            advertisement__ad_contacts__contact__methods__is_valid=True,
        )
        .values("id")
        .distinct()
        .count()
    )

    total_leads = agg["total_leads"] or 0
    confirmed_bookings = agg["confirmed_bookings"] or 0
    conversion_rate = round((confirmed_bookings / total_leads) * 100, 2) if total_leads > 0 else 0.0
    booking_val = (agg["total_booking_value"] or Decimal("0.00")).quantize(Decimal("0.01"))

    return {
        "total_advertisements_discovered": total_ads,
        "relevant_advertisements": relevant_ads,
        "total_leads": total_leads,
        "qualified_leads": agg["qualified_leads"] or 0,
        "high_priority_leads": agg["high_priority_leads"] or 0,
        "leads_with_phone": leads_with_phone,
        "leads_with_email": leads_with_email,
        "potential_overnight_stays": agg["potential_overnight_stays"] or 0,
        "confirmed_overnight_stays": agg["confirmed_overnight_stays"] or 0,
        "confirmed_bookings": confirmed_bookings,
        "lead_conversion_rate": conversion_rate,
        "total_booking_value": str(booking_val),
    }


def get_organization_overview_metrics(
    *,
    organization: Organization,
    hotel_id: UUID | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
) -> dict[str, Any]:
    """Compute Section 16 overview KPIs scoped strictly to the organization (and optional hotel)."""
    leads_qs = LeadMatch.objects.for_organization(organization.id).filter(
        is_duplicate_secondary=False
    )
    sr_qs = SearchResult.objects.for_organization(organization.id).filter(
        advertisement__isnull=False
    )

    if hotel_id is not None:
        leads_qs = leads_qs.filter(hotel_id=hotel_id)
        sr_qs = sr_qs.filter(search_job__hotel_id=hotel_id)

    if date_from is not None:
        leads_qs = leads_qs.filter(created_at__date__gte=date_from)
        sr_qs = sr_qs.filter(created_at__date__gte=date_from)

    if date_to is not None:
        leads_qs = leads_qs.filter(created_at__date__lte=date_to)
        sr_qs = sr_qs.filter(created_at__date__lte=date_to)

    return _compute_metrics_from_qs(
        organization=organization,
        leads_qs=leads_qs,
        search_results_qs=sr_qs,
    )


def get_hotel_wise_report(
    *,
    organization: Organization,
    date_from: date | None = None,
    date_to: date | None = None,
) -> list[dict[str, Any]]:
    """Return KPI breakdown per active hotel in the organization."""
    hotels = HotelProfile.objects.for_organization(organization.id).filter(is_active=True).order_by("name")
    report: list[dict[str, Any]] = []
    for hotel in hotels:
        metrics = get_organization_overview_metrics(
            organization=organization,
            hotel_id=hotel.id,
            date_from=date_from,
            date_to=date_to,
        )
        report.append(
            {
                "hotel_id": str(hotel.id),
                "hotel_name": hotel.name,
                "city": hotel.city,
                "state": hotel.state,
                **metrics,
            }
        )
    return report


def get_daily_summary_report(
    *,
    organization: Organization,
    hotel_id: UUID | None = None,
    days: int = 30,
) -> list[dict[str, Any]]:
    """Return daily lead discovery & qualification counts over the trailing N days."""
    since_date = timezone.localdate() - timedelta(days=max(1, days) - 1)
    leads_qs = LeadMatch.objects.for_organization(organization.id).filter(
        is_duplicate_secondary=False,
        created_at__date__gte=since_date,
    )
    sr_qs = SearchResult.objects.for_organization(organization.id).filter(
        advertisement__isnull=False,
        created_at__date__gte=since_date,
    )
    if hotel_id is not None:
        leads_qs = leads_qs.filter(hotel_id=hotel_id)
        sr_qs = sr_qs.filter(search_job__hotel_id=hotel_id)

    ad_rows = (
        sr_qs.annotate(day=TruncDate("created_at"))
        .values("day")
        .annotate(ads_discovered=Count("advertisement_id", distinct=True))
    )
    lead_rows = (
        leads_qs.annotate(day=TruncDate("created_at"))
        .values("day")
        .annotate(
            total_leads=Count("id"),
            qualified_leads=Count(
                "id",
                filter=Q(priority_tier__in=[PriorityTier.HIGH_PRIORITY, PriorityTier.QUALIFIED]),
            ),
            high_priority_leads=Count("id", filter=Q(priority_tier=PriorityTier.HIGH_PRIORITY)),
            confirmed_bookings=Count("id", filter=Q(crm_status=LeadCRMStatus.BOOKING_CONFIRMED)),
        )
    )

    by_day: dict[date, dict[str, Any]] = {}
    for row in ad_rows:
        d = row["day"]
        if d is not None:
            by_day.setdefault(
                d,
                {
                    "date": d.isoformat(),
                    "ads_discovered": 0,
                    "total_leads": 0,
                    "qualified_leads": 0,
                    "high_priority_leads": 0,
                    "confirmed_bookings": 0,
                },
            )["ads_discovered"] = row["ads_discovered"]

    for row in lead_rows:
        d = row["day"]
        if d is not None:
            entry = by_day.setdefault(
                d,
                {
                    "date": d.isoformat(),
                    "ads_discovered": 0,
                    "total_leads": 0,
                    "qualified_leads": 0,
                    "high_priority_leads": 0,
                    "confirmed_bookings": 0,
                },
            )
            entry["total_leads"] = row["total_leads"]
            entry["qualified_leads"] = row["qualified_leads"]
            entry["high_priority_leads"] = row["high_priority_leads"]
            entry["confirmed_bookings"] = row["confirmed_bookings"]

    return [by_day[d] for d in sorted(by_day.keys(), reverse=True)]
