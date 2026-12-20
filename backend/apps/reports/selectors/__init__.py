from uuid import UUID

from django.db.models import QuerySet
from rest_framework.exceptions import NotFound

from apps.organizations.models import Organization
from apps.reports.models import ReportExportJob


def list_export_jobs_for_organization(
    *,
    organization: Organization,
) -> QuerySet[ReportExportJob]:
    return (
        ReportExportJob.objects.for_organization(organization.id)
        .select_related("hotel", "requested_by")
        .order_by("-created_at")
    )


def get_export_job_for_organization(
    *,
    organization: Organization,
    export_id: UUID,
) -> ReportExportJob:
    job = (
        list_export_jobs_for_organization(organization=organization)
        .filter(id=export_id)
        .first()
    )
    if job is None:
        raise NotFound("Report export job not found in this organization.")
    return job
