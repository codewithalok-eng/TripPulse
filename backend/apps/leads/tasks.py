from celery import shared_task

from apps.leads.services import generate_leads_for_extraction_run


@shared_task
def generate_leads_for_extraction_run_task(extraction_run_id: str) -> int:
    """Evaluate and score hotel-specific LeadMatch records on the intelligence queue."""
    leads = generate_leads_for_extraction_run(extraction_run_id=extraction_run_id)
    return len(leads)
