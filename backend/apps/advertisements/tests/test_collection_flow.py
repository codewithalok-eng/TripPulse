import httpx
import pytest
import respx
from django.core.cache import cache
from django.urls import reverse
from rest_framework import status

from apps.accounts.tests.factories import UserFactory
from apps.advertisements.models import (
    Advertisement,
    AdvertisementVersion,
    AvailabilityStatus,
    CollectionRun,
    CollectionStatus,
)
from apps.advertisements.services import collect_url
from apps.advertisements.services.fetcher import FetchedDocument, HttpxPageFetcher, MockPageFetcher
from apps.hotels.tests.factories import HotelProfileFactory
from apps.organizations.services import create_organization
from apps.search.models import SearchResult
from apps.search.services import create_and_dispatch_search_job, execute_search_job
from apps.sources.models import Source
from integrations.base import TransientProviderError
from integrations.search_providers import RawSearchHit
from integrations.search_providers.mock import MockSearchProvider


@pytest.mark.django_db
def test_search_triggers_advertisement_collection_for_hotel_nexus(
    api_client, django_capture_on_commit_callbacks
):
    owner = UserFactory(email="owner@nexus.test")
    org, _ = create_organization(creator=owner, name="Nexus Hospitality")
    hotel = HotelProfileFactory(organization=org, name="Hotel Nexus", city="Lucknow")

    api_client.force_authenticate(user=owner)
    with django_capture_on_commit_callbacks(execute=True):
        resp = api_client.post(
            reverse("search:search-job-list-create"),
            {"hotel_id": str(hotel.id), "max_queries": 3},
            format="json",
        )
    assert resp.status_code == status.HTTP_201_CREATED

    # Both discovered SearchResults should now be collected and linked to Advertisement records
    results = SearchResult.objects.filter(search_job_id=resp.data["id"]).select_related("advertisement")
    assert results.count() == 2
    assert all(r.advertisement is not None for r in results)

    ads_resp = api_client.get(reverse("advertisements:advertisement-list"))
    assert ads_resp.status_code == status.HTTP_200_OK
    assert ads_resp.data["count"] == 2

    first_ad_id = ads_resp.data["results"][0]["id"]
    detail = api_client.get(
        reverse("advertisements:advertisement-detail", kwargs={"advertisement_id": first_ad_id})
    )
    assert detail.status_code == status.HTTP_200_OK
    assert len(detail.data["versions"]) == 1
    assert detail.data["versions"][0]["version_number"] == 1
    assert "Lucknow" in detail.data["versions"][0]["raw_content"]
    assert detail.data["collection_runs"][0]["status"] == CollectionStatus.SUCCEEDED


@pytest.mark.django_db
def test_advertisement_dedup_versioning_and_recollect_api(
    api_client, django_capture_on_commit_callbacks
):
    owner = UserFactory(email="ver@nexus.test")
    org, _ = create_organization(creator=owner, name="Nexus Versioning")
    hotel = HotelProfileFactory(organization=org, name="Hotel Nexus")
    source = Source.objects.get(code="mock_search")
    target = "https://example-travels.test/tours/delhi-varanasi-ayodhya-dec-2026"

    with django_capture_on_commit_callbacks(execute=True):
        api_client.force_authenticate(user=owner)
        api_client.post(
            reverse("search:search-job-list-create"),
            {"hotel_id": str(hotel.id), "max_queries": 1},
            format="json",
        )

    ad = Advertisement.objects.get(canonical_url=target)
    assert ad.versions.count() == 1

    # Re-collecting identical content logs UNCHANGED without creating version 2
    _, run_unchanged = collect_url(target_url=target, source=source)
    assert run_unchanged.status == CollectionStatus.UNCHANGED
    assert ad.versions.count() == 1

    # Re-collecting updated content creates version 2 while preserving version 1
    updated_fetcher = MockPageFetcher(
        pages={
            target: FetchedDocument(
                url=target,
                http_status=200,
                content_type="text/html",
                body="<html><head><title>Updated Tour</title></head><body><p>Now 30 travellers via Lucknow.</p></body></html>",
            )
        }
    )
    _, run_v2 = collect_url(target_url=target, source=source, fetcher=updated_fetcher)
    assert run_v2.status == CollectionStatus.SUCCEEDED
    assert ad.versions.count() == 2
    assert list(ad.versions.values_list("version_number", flat=True)) == [2, 1]

    # Manual recollect endpoint works for authorized manager/owner
    recollect_resp = api_client.post(
        reverse("advertisements:advertisement-recollect", kwargs={"advertisement_id": ad.id})
    )
    assert recollect_resp.status_code == status.HTTP_202_ACCEPTED


@pytest.mark.django_db
def test_reusable_global_ads_with_tenant_visibility_isolation(api_client):
    owner_a = UserFactory(email="a@nexus.test")
    owner_b = UserFactory(email="b@other.test")
    org_a, _ = create_organization(creator=owner_a, name="Org A")
    org_b, _ = create_organization(creator=owner_b, name="Org B")
    hotel_a = HotelProfileFactory(organization=org_a, name="Hotel A")
    hotel_b = HotelProfileFactory(organization=org_b, name="Hotel B")

    # Org A discovers 2 ads
    job_a = create_and_dispatch_search_job(
        organization=org_a, hotel_id=hotel_a.id, dispatch_async=False
    )
    execute_search_job(job_id=job_a.id)
    assert Advertisement.objects.count() == 2

    # Org B discovers only 1 of those 2 URLs; global Advertisement row is reused, not duplicated
    single_hit_provider = MockSearchProvider(
        custom_hits=[
            RawSearchHit(
                url="https://example-travels.test/tours/delhi-varanasi-ayodhya-dec-2026",
                title="Delhi to Varanasi",
                snippet="Travel through Lucknow",
                rank_position=1,
                source_domain="example-travels.test",
            )
        ]
    )
    job_b = create_and_dispatch_search_job(
        organization=org_b, hotel_id=hotel_b.id, dispatch_async=False
    )
    execute_search_job(job_id=job_b.id, provider_override=single_hit_provider)
    assert Advertisement.objects.count() == 2

    # Org B sees only the 1 ad it discovered, and gets 404 on Org A's exclusive ad
    api_client.force_authenticate(user=owner_b)
    b_list = api_client.get(reverse("advertisements:advertisement-list"))
    assert b_list.status_code == status.HTTP_200_OK
    assert b_list.data["count"] == 1

    exclusive_ad = Advertisement.objects.get(
        canonical_url="https://awadh-holidays.test/packages/lucknow-ayodhya-group-dec-2026"
    )
    assert (
        api_client.get(
            reverse(
                "advertisements:advertisement-detail",
                kwargs={"advertisement_id": exclusive_ad.id},
            )
        ).status_code
        == status.HTTP_404_NOT_FOUND
    )


@pytest.mark.django_db
@respx.mock
def test_robots_txt_compliance_unavailable_pages_and_rate_limit_retries():
    cache.clear()
    source = Source.objects.get(code="mock_search")
    fetcher = HttpxPageFetcher(user_agent="TripPulseBot/1.0")

    # 1. robots.txt disallows /private-tour/ -> never fetch target URL
    respx.get("https://tours.example.in/robots.txt").mock(
        return_value=httpx.Response(200, text="User-agent: *\nDisallow: /private-tour/\n")
    )
    disallowed_route = respx.get("https://tours.example.in/private-tour/package-1").mock(
        return_value=httpx.Response(200, text="Should never be requested")
    )
    ad_blocked, run_blocked = collect_url(
        target_url="https://tours.example.in/private-tour/package-1",
        source=source,
        fetcher=fetcher,
    )
    assert disallowed_route.called is False
    assert run_blocked.status == CollectionStatus.SKIPPED_ROBOTS
    assert ad_blocked is not None
    assert ad_blocked.availability_status == AvailabilityStatus.BLOCKED_ROBOTS

    # 2. HTTP 404 marks page unavailable without crashing
    respx.get("https://tours.example.in/expired-package").mock(return_value=httpx.Response(404))
    _, run_404 = collect_url(
        target_url="https://tours.example.in/expired-package",
        source=source,
        fetcher=fetcher,
    )
    assert run_404.status == CollectionStatus.UNAVAILABLE
    assert run_404.http_status == 404

    # 3. HTTP 429 records RATE_LIMITED and raises TransientProviderError for Celery retry
    respx.get("https://tours.example.in/busy-package").mock(return_value=httpx.Response(429))
    with pytest.raises(TransientProviderError):
        collect_url(
            target_url="https://tours.example.in/busy-package",
            source=source,
            fetcher=fetcher,
            retry_count=1,
        )
    assert CollectionRun.objects.filter(
        target_url="https://tours.example.in/busy-package",
        status=CollectionStatus.RATE_LIMITED,
        retry_count=1,
    ).exists()
    assert AdvertisementVersion.objects.filter(
        advertisement__canonical_url="https://tours.example.in/busy-package"
    ).count() == 0
