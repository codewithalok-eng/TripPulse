from decimal import Decimal
from typing import Any

from django.db.models import Count, Q, Sum

from apps.accounts.models import User
from apps.advertisements.models import CollectionRun, CollectionStatus
from apps.hotels.models import HotelProfile
from apps.leads.models import LeadCRMStatus, LeadMatch, PriorityTier
from apps.organizations.models import Organization, OrganizationStatus
from apps.search.models import SearchJob, SearchJobStatus, SearchQuery
from apps.sources.models import Source
from apps.subscriptions.models import (
    BillingTransaction,
    BillingTransactionStatus,
    SubscriptionPlan,
)
from apps.travel_intelligence.models import ExtractionRun, ExtractionStatus


def get_platform_overview_metrics() -> dict[str, Any]:
    """Aggregate platform-wide operational, AI cost, search, lead, and revenue metrics."""
    org_agg = Organization.objects.aggregate(
        total=Count("id"),
        active=Count("id", filter=Q(status=OrganizationStatus.ACTIVE)),
        suspended=Count("id", filter=Q(status=OrganizationStatus.SUSPENDED)),
    )
    user_agg = User.objects.aggregate(
        total=Count("id"),
        active=Count("id", filter=Q(is_active=True)),
        verified=Count("id", filter=Q(is_email_verified=True)),
    )
    hotel_count = HotelProfile.objects.filter(is_active=True).count()

    search_agg = SearchJob.objects.aggregate(
        total_jobs=Count("id"),
        failed_jobs=Count("id", filter=Q(status=SearchJobStatus.FAILED)),
    )
    total_queries = SearchQuery.objects.count()

    collection_agg = CollectionRun.objects.aggregate(
        total_runs=Count("id"),
        failed_runs=Count(
            "id",
            filter=Q(status__in=[CollectionStatus.FAILED, CollectionStatus.RATE_LIMITED]),
        ),
        robots_skipped=Count("id", filter=Q(status=CollectionStatus.SKIPPED_ROBOTS)),
    )

    ai_agg = ExtractionRun.objects.aggregate(
        total_runs=Count("id"),
        failed_runs=Count("id", filter=Q(status=ExtractionStatus.FAILED)),
        input_tokens=Sum("input_tokens"),
        output_tokens=Sum("output_tokens"),
        estimated_cost_usd=Sum("estimated_cost_usd"),
    )

    lead_agg = LeadMatch.objects.aggregate(
        total_leads=Count("id"),
        high_priority_leads=Count("id", filter=Q(priority_tier=PriorityTier.HIGH_PRIORITY)),
        confirmed_bookings=Count("id", filter=Q(crm_status=LeadCRMStatus.BOOKING_CONFIRMED)),
        total_booking_value=Sum(
            "booking_value", filter=Q(crm_status=LeadCRMStatus.BOOKING_CONFIRMED)
        ),
    )

    revenue_val = (
        BillingTransaction.objects.filter(status=BillingTransactionStatus.PAID)
        .aggregate(total=Sum("amount"))
        .get("total")
        or Decimal("0.00")
    ).quantize(Decimal("0.01"))

    cost_usd = (ai_agg["estimated_cost_usd"] or Decimal("0.000000")).quantize(Decimal("0.000001"))
    booking_val = (lead_agg["total_booking_value"] or Decimal("0.00")).quantize(Decimal("0.01"))

    return {
        "organizations": {
            "total": org_agg["total"] or 0,
            "active": org_agg["active"] or 0,
            "suspended": org_agg["suspended"] or 0,
        },
        "users": {
            "total": user_agg["total"] or 0,
            "active": user_agg["active"] or 0,
            "verified": user_agg["verified"] or 0,
        },
        "active_hotels": hotel_count,
        "search_consumption": {
            "total_jobs": search_agg["total_jobs"] or 0,
            "failed_jobs": search_agg["failed_jobs"] or 0,
            "total_queries": total_queries,
        },
        "collection": {
            "total_runs": collection_agg["total_runs"] or 0,
            "failed_runs": collection_agg["failed_runs"] or 0,
            "robots_skipped": collection_agg["robots_skipped"] or 0,
        },
        "ai_consumption": {
            "total_runs": ai_agg["total_runs"] or 0,
            "failed_runs": ai_agg["failed_runs"] or 0,
            "input_tokens": ai_agg["input_tokens"] or 0,
            "output_tokens": ai_agg["output_tokens"] or 0,
            "estimated_cost_usd": str(cost_usd),
        },
        "leads_and_conversions": {
            "total_leads": lead_agg["total_leads"] or 0,
            "high_priority_leads": lead_agg["high_priority_leads"] or 0,
            "confirmed_bookings": lead_agg["confirmed_bookings"] or 0,
            "total_booking_value": str(booking_val),
        },
        "billing": {
            "paid_revenue_inr": str(revenue_val),
        },
    }


def list_platform_organizations() -> list[dict[str, Any]]:
    orgs = Organization.objects.annotate(
        hotel_count=Count("hotelprofile", distinct=True),
        member_count=Count("memberships", filter=Q(memberships__is_active=True), distinct=True),
        lead_count=Count("leadmatch", distinct=True),
    ).order_by("-created_at")

    rows: list[dict[str, Any]] = []
    for org in orgs:
        latest_sub = org.subscription_set.select_related("plan").order_by("-created_at").first()
        rows.append(
            {
                "id": str(org.id),
                "name": org.name,
                "slug": org.slug,
                "status": org.status,
                "country": org.country,
                "plan_code": latest_sub.plan.code if latest_sub else "NONE",
                "subscription_status": latest_sub.status if latest_sub else "NONE",
                "hotel_count": org.hotel_count,
                "member_count": org.member_count,
                "lead_count": org.lead_count,
                "created_at": org.created_at.isoformat(),
            }
        )
    return rows


def list_failed_platform_jobs(*, limit: int = 25) -> dict[str, list[dict[str, Any]]]:
    failed_searches = [
        {
            "id": str(j.id),
            "organization": j.organization.name,
            "hotel": j.hotel.name,
            "status": j.status,
            "error_message": j.error_message,
            "created_at": j.created_at.isoformat(),
        }
        for j in SearchJob.objects.filter(
            status__in=[SearchJobStatus.FAILED, SearchJobStatus.PARTIAL]
        )
        .select_related("organization", "hotel")
        .order_by("-created_at")[:limit]
    ]

    failed_collections = [
        {
            "id": str(c.id),
            "source": c.source.code,
            "target_url": c.target_url,
            "status": c.status,
            "http_status": c.http_status,
            "error_message": c.error_message,
            "collected_at": c.collected_at.isoformat(),
        }
        for c in CollectionRun.objects.filter(
            status__in=[CollectionStatus.FAILED, CollectionStatus.RATE_LIMITED]
        )
        .select_related("source")
        .order_by("-collected_at")[:limit]
    ]

    failed_extractions = [
        {
            "id": str(e.id),
            "provider": e.provider_name,
            "model": e.model_name,
            "status": e.status,
            "error_message": e.error_message,
            "executed_at": e.executed_at.isoformat(),
        }
        for e in ExtractionRun.objects.filter(status=ExtractionStatus.FAILED).order_by(
            "-executed_at"
        )[:limit]
    ]

    return {
        "search_jobs": failed_searches,
        "collection_runs": failed_collections,
        "extraction_runs": failed_extractions,
    }


def list_all_platform_hotels() -> list[dict[str, Any]]:
    return [
        {
            "id": str(h.id),
            "organization": h.organization.name,
            "name": h.name,
            "city": h.city,
            "state": h.state,
            "total_rooms": h.total_rooms,
            "max_group_capacity": h.max_group_capacity,
            "is_active": h.is_active,
        }
        for h in HotelProfile.objects.select_related("organization").order_by("organization__name", "name")
    ]


def list_all_sources() -> list[Source]:
    return list(Source.objects.all().order_by("name"))


def list_all_plans() -> list[SubscriptionPlan]:
    return list(SubscriptionPlan.objects.all().order_by("monthly_price_inr"))
