from celery import shared_task

from apps.reports.services import execute_export_job


@shared_task
def generate_excel_export_task(export_job_id: str) -> str:
    """Generate a filtered Excel workbook asynchronously on the reporting queue."""
    job = execute_export_job(export_job_id=export_job_id)
    return str(job.status)
