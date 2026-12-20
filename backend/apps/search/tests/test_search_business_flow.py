from datetime import date, datetime
from zoneinfo import ZoneInfo

import pytest
from django.urls import reverse
from rest_framework import status

from apps.accounts.tests.factories import UserFactory
from apps.hotels.models import HotelKeyword, HotelSearchConfiguration, KeywordCategory
from apps.hotels.tests.factories import HotelProfileFactory
from apps.organizations.models import OrganizationMembership, RoleCode
from apps.organizations.services import create_organization, ensure_default_roles
from apps.search.models import SearchJob, SearchJobStatus, SearchQueryStatus, SearchTriggerType
from apps.search.services import (
    canonicalize_url,
    create_and_dispatch_search_job,
    cron_matches_datetime,
    dispatch_due_scheduled_searches,
)
from apps.subscriptions.models import PlanCode, SubscriptionPlan, UsageMetricType, UsageRecord


@pytest.mark.django_db
def test_search_job_e2e_discovers_deduplicated_hotel_nexus_leads(
    api_client, django_capture_on_commit_callbacks
):
    owner = UserFactory(email="owner@nexus.test")
    sales = UserFactory(email="sales@nexus.test")
    org, _ = create_organization(creator=owner, name="Nexus Hospitality")
    roles = ensure_default_roles()
    OrganizationMembership.objects.create(
        organization=org,
        user=sales,
        role=roles[RoleCode.HOTEL_SALES_EXEC],
    )

    hotel = HotelProfileFactory(
        organization=org,
        name="Hotel Nexus",
        city="Lucknow",
        state="Uttar Pradesh",
        nearby_landmark="Charbagh",
    )
    HotelSearchConfiguration.objects.create(
        organization=org,
        hotel=hotel,
        target_start_date=date(2026, 12, 20),
        target_end_date=date(2026, 12, 30),
        min_group_size=5,
        max_group_size=40,
        nearby_cities=["Ayodhya", "Varanasi"],
        travel_categories=["group tour"],
    )
    HotelKeyword.objects.create(
        organization=org,
        hotel=hotel,
        keyword="Lucknow tour",
        category=KeywordCategory.CITY,
    )

    # Sales executive can list sources & search jobs, but cannot trigger one
    api_client.force_authenticate(user=sales)
    assert api_client.get(reverse("sources:source-list")).status_code == status.HTTP_200_OK
    assert (
        api_client.post(
            reverse("search:search-job-list-create"),
            {"hotel_id": str(hotel.id)},
            format="json",
        ).status_code
        == status.HTTP_403_FORBIDDEN
    )

    # Owner triggers search job with Idempotency-Key
    api_client.force_authenticate(user=owner)
    with django_capture_on_commit_callbacks(execute=True):
        resp = api_client.post(
            reverse("search:search-job-list-create"),
            {"hotel_id": str(hotel.id), "max_queries": 5},
            format="json",
            HTTP_IDEMPOTENCY_KEY="nexus-lko-run-1",
        )
        assert resp.status_code == status.HTTP_201_CREATED
    job_id = resp.data["id"]

    detail_resp = api_client.get(reverse("search:search-job-detail", kwargs={"job_id": job_id}))
    assert detail_resp.status_code == status.HTTP_200_OK
    assert detail_resp.data["status"] == SearchJobStatus.COMPLETED
    assert detail_resp.data["total_queries"] == 5
    assert detail_resp.data["executed_queries"] == 5
    # MockSearchProvider returns same 2 URLs across multiple queries; job deduplicates to 2 unique results!
    assert detail_resp.data["total_results"] == 2
    urls = [r["canonical_url"] for r in detail_resp.data["results"]]
    assert "https://example-travels.test/tours/delhi-varanasi-ayodhya-dec-2026" in urls
    assert "https://awadh-holidays.test/packages/lucknow-ayodhya-group-dec-2026" in urls

    # Repeating with same Idempotency-Key returns same SearchJob without consuming extra quota
    repeat = api_client.post(
        reverse("search:search-job-list-create"),
        {"hotel_id": str(hotel.id), "max_queries": 5},
        format="json",
        HTTP_IDEMPOTENCY_KEY="nexus-lko-run-1",
    )
    assert repeat.status_code == status.HTTP_201_CREATED
    assert repeat.data["id"] == job_id
    assert UsageRecord.objects.filter(organization=org, metric_type=UsageMetricType.SEARCH_JOB).count() == 1


@pytest.mark.django_db
def test_search_quota_enforcement_blocks_excess_jobs(api_client, django_capture_on_commit_callbacks):
    owner = UserFactory(email="quota@nexus.test")
    org, _ = create_organization(creator=owner, name="Quota Hotel Group")
    hotel = HotelProfileFactory(organization=org, name="Hotel Quota")
    SubscriptionPlan.objects.filter(code=PlanCode.STARTER).update(monthly_search_limit=2)

    api_client.force_authenticate(user=owner)
    for idx in range(2):
        with django_capture_on_commit_callbacks(execute=True):
            ok = api_client.post(
                reverse("search:search-job-list-create"),
                {"hotel_id": str(hotel.id), "max_queries": 2},
                format="json",
                HTTP_IDEMPOTENCY_KEY=f"run-{idx}",
            )
        assert ok.status_code == status.HTTP_201_CREATED

    blocked = api_client.post(
        reverse("search:search-job-list-create"),
        {"hotel_id": str(hotel.id), "max_queries": 2},
        format="json",
        HTTP_IDEMPOTENCY_KEY="run-3",
    )
    assert blocked.status_code == status.HTTP_429_TOO_MANY_REQUESTS
    assert blocked.data["error"]["code"] == "QUOTA_EXCEEDED"


@pytest.mark.django_db
def test_search_job_cancellation_and_cross_tenant_isolation(api_client):
    owner_a = UserFactory(email="a@nexus.test")
    owner_b = UserFactory(email="b@rival.test")
    org_a, _ = create_organization(creator=owner_a, name="Org A")
    create_organization(creator=owner_b, name="Org B")
    hotel_a = HotelProfileFactory(organization=org_a, name="Hotel A")

    job = create_and_dispatch_search_job(
        organization=org_a,
        hotel_id=hotel_a.id,
        triggered_by=owner_a,
        dispatch_async=False,
    )

    # Org B cannot view or cancel Org A's SearchJob
    api_client.force_authenticate(user=owner_b)
    assert (
        api_client.get(reverse("search:search-job-detail", kwargs={"job_id": job.id})).status_code
        == status.HTTP_404_NOT_FOUND
    )
    assert (
        api_client.post(reverse("search:search-job-cancel", kwargs={"job_id": job.id})).status_code
        == status.HTTP_404_NOT_FOUND
    )

    # Org A cancels pending job
    api_client.force_authenticate(user=owner_a)
    cancel_resp = api_client.post(reverse("search:search-job-cancel", kwargs={"job_id": job.id}))
    assert cancel_resp.status_code == status.HTTP_200_OK
    assert cancel_resp.data["status"] == SearchJobStatus.CANCELLED
    assert not job.queries.filter(status=SearchQueryStatus.PENDING).exists()


@pytest.mark.django_db
def test_scheduled_search_dispatcher_runs_on_matching_cron():
    owner = UserFactory(email="sched@nexus.test")
    org, _ = create_organization(creator=owner, name="Scheduled Org")
    hotel = HotelProfileFactory(organization=org, name="Hotel Nexus Scheduled")
    HotelSearchConfiguration.objects.create(
        organization=org,
        hotel=hotel,
        target_start_date=date(2026, 12, 20),
        target_end_date=date(2026, 12, 30),
        min_group_size=5,
        max_group_size=40,
        schedule_cron="0 6 * * *",
        is_auto_search_enabled=True,
    )

    kolkata = ZoneInfo("Asia/Kolkata")
    non_matching = datetime(2026, 12, 13, 6, 5, tzinfo=kolkata)
    matching = datetime(2026, 12, 13, 6, 0, tzinfo=kolkata)

    assert cron_matches_datetime("0 6 * * *", non_matching) is False
    assert cron_matches_datetime("0 6 * * *", matching) is True

    assert dispatch_due_scheduled_searches(now=non_matching) == 0
    assert dispatch_due_scheduled_searches(now=matching) == 1
    # Calling again in the same minute is idempotent (no duplicate job created)
    assert dispatch_due_scheduled_searches(now=matching) == 1
    assert SearchJob.objects.filter(
        organization=org, trigger_type=SearchTriggerType.SCHEDULED
    ).count() == 1


def test_canonicalize_url_strips_tracking_parameters():
    u1 = canonicalize_url("HTTPS://Example.COM/tours/lucknow/?utm_source=google&fbclid=abc#top")
    u2 = canonicalize_url("https://example.com/tours/lucknow")
    assert u1 == u2
    assert u1 == "https://example.com/tours/lucknow"
