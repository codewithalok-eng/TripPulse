from uuid import UUID

from django.db.models import QuerySet
from rest_framework.exceptions import NotFound

from apps.organizations.models import Organization
from apps.search.models import SearchJob


def list_search_jobs_for_organization(
    *,
    organization: Organization,
) -> QuerySet[SearchJob]:
    return (
        SearchJob.objects.for_organization(organization.id)
        .select_related("hotel", "triggered_by")
        .order_by("-created_at")
    )


def get_search_job_for_organization(
    *,
    organization: Organization,
    job_id: UUID,
) -> SearchJob:
    job = (
        SearchJob.objects.for_organization(organization.id)
        .select_related("hotel", "config", "triggered_by")
        .prefetch_related("queries", "results", "queries__source", "results__source")
        .filter(id=job_id)
        .first()
    )
    if job is None:
        raise NotFound("Search job not found in this organization.")
    return job
