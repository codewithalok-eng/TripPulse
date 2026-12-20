from pathlib import Path
from typing import Any
from uuid import UUID

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from apps.accounts.models import User
from apps.analytics.selectors import get_organization_overview_metrics
from apps.hotels.selectors import get_hotel_for_organization
from apps.leads.filters import LeadMatchFilter
from apps.leads.selectors import list_leads_for_organization
from apps.organizations.models import Organization
from apps.reports.models import ExportJobStatus, ReportExportJob
from apps.reports.services.excel_exporter import build_leads_excel_workbook


@transaction.atomic
def create_export_job(
    *,
    organization: Organization,
    requested_by: User | None,
    filters_payload: dict[str, Any] | None = None,
    dispatch_async: bool = True,
) -> ReportExportJob:
    """Create a tenant-scoped Excel export job and queue async generation."""
    clean_filters: dict[str, Any] = {
        k: str(v) if isinstance(v, UUID) else v
        for k, v in (filters_payload or {}).items()
        if v is not None and v != ""
    }

    hotel = None
    if "hotel" in clean_filters:
        hotel = get_hotel_for_organization(
            organization=organization,
            hotel_id=UUID(str(clean_filters["hotel"])),
        )
        clean_filters["hotel"] = str(hotel.id)

    timestamp_slug = timezone.now().strftime("%Y%m%d_%H%M%S")
    hotel_slug = hotel.city.lower().replace(" ", "_") if hotel else "all_hotels"
    file_name = f"hotel_leads_{hotel_slug}_{timestamp_slug}.xlsx"

    job = ReportExportJob.objects.create(
        organization=organization,
        requested_by=requested_by,
        hotel=hotel,
        status=ExportJobStatus.PENDING,
        filters_payload=clean_filters,
        file_name=file_name,
    )

    if dispatch_async:
        from apps.reports.tasks import generate_excel_export_task

        job_id_str = str(job.id)
        transaction.on_commit(lambda: generate_excel_export_task.delay(job_id_str))

    return job


def execute_export_job(*, export_job_id: UUID | str) -> ReportExportJob:
    """Execute a ReportExportJob idempotently and write a safe .xlsx file."""
    with transaction.atomic():
        # Lock only reports_export_job (`of=("self",)`): `hotel` is nullable so PostgreSQL
        # forbids `FOR UPDATE` across the outer-joined `hotels_hotel_profile` table.
        job = (
            ReportExportJob.objects.select_for_update(of=("self",))
            .select_related("organization", "hotel")
            .filter(id=export_job_id)
            .first()
        )
        if job is None:
            raise ValueError(f"Export job {export_job_id} not found.")
        if job.status == ExportJobStatus.COMPLETED and job.file_path:
            return job
        job.status = ExportJobStatus.PROCESSING
        job.save(update_fields=["status", "updated_at"])

    try:
        qs = list_leads_for_organization(organization=job.organization)
        filtered = LeadMatchFilter(job.filters_payload, queryset=qs).qs
        leads = list(filtered)

        summary = get_organization_overview_metrics(
            organization=job.organization,
            hotel_id=job.hotel_id,
        )

        export_dir = Path(settings.MEDIA_ROOT).resolve() / "exports" / str(job.organization_id)
        output_path = (export_dir / f"{job.id}.xlsx").resolve()
        if not str(output_path).startswith(str(export_dir.resolve())):
            raise ValueError("Invalid export path resolution.")

        row_count = build_leads_excel_workbook(
            leads=leads,
            summary_metrics=summary,
            output_path=output_path,
        )

        job.row_count = row_count
        job.file_path = str(output_path)
        job.status = ExportJobStatus.COMPLETED
        job.completed_at = timezone.now()
        job.save(
            update_fields=[
                "row_count",
                "file_path",
                "status",
                "completed_at",
                "updated_at",
            ]
        )
    except Exception as exc:
        job.status = ExportJobStatus.FAILED
        job.error_message = str(exc)
        job.save(update_fields=["status", "error_message", "updated_at"])
        raise

    return job
