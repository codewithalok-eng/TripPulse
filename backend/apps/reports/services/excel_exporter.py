from pathlib import Path
from typing import Any

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from apps.contacts.models import ContactMethodType
from apps.leads.models import LeadMatch

FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")


def sanitize_excel_cell(value: Any) -> Any:
    """Prevent CSV/Excel formula injection on untrusted extracted text."""
    if value is None:
        return ""
    if isinstance(value, (int, float)):
        return value
    text = str(value)
    if text.startswith(FORMULA_PREFIXES):
        return f"'{text}"
    return text


def _extract_contact_columns(lead: LeadMatch) -> tuple[str, str, str, str, str]:
    companies: list[str] = []
    persons: list[str] = []
    phones: list[str] = []
    whatsapps: list[str] = []
    emails: list[str] = []

    for ac in lead.advertisement.ad_contacts.all():
        if ac.contact.company_name:
            companies.append(ac.contact.company_name)
        if ac.contact.contact_person:
            persons.append(ac.contact.contact_person)
        for m in ac.contact.methods.all():
            if not m.is_valid:
                continue
            if m.method_type == ContactMethodType.PHONE:
                phones.append(m.normalized_value)
            elif m.method_type == ContactMethodType.WHATSAPP:
                whatsapps.append(m.normalized_value)
            elif m.method_type == ContactMethodType.EMAIL:
                emails.append(m.normalized_value)

    return (
        ", ".join(dict.fromkeys(companies)),
        ", ".join(dict.fromkeys(persons)),
        ", ".join(dict.fromkeys(phones)),
        ", ".join(dict.fromkeys(whatsapps)),
        ", ".join(dict.fromkeys(emails)),
    )


def build_leads_excel_workbook(
    *,
    leads: list[LeadMatch],
    summary_metrics: dict[str, Any],
    output_path: Path,
) -> int:
    """Generate a formatted, formula-safe .xlsx report for qualified hotel leads."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    wb = Workbook()

    # Sheet 1: Leads
    ws = wb.active
    assert ws is not None
    ws.title = "Qualified Leads"
    ws.freeze_panes = "A2"

    headers = [
        "Hotel",
        "Package Name",
        "Score",
        "Priority Tier",
        "Target City",
        "Route Classification",
        "Overnight Classification",
        "Date Match",
        "Departure Date",
        "Est. Arrival Date",
        "Group Size",
        "Company Name",
        "Contact Person",
        "Phone",
        "WhatsApp",
        "Email",
        "CRM Status",
        "Duplicate Secondary",
        "Score Reasons",
        "Source URL",
    ]
    header_fill = PatternFill(start_color="1F4E78", end_color="1F4E78", fill_type="solid")
    header_font = Font(color="FFFFFF", bold=True)

    ws.append(headers)
    for col_idx in range(1, len(headers) + 1):
        cell = ws.cell(row=1, column=col_idx)
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal="left", vertical="center")

    for lead in leads:
        pkg = lead.trip_package
        company, person, phones, whatsapps, emails = _extract_contact_columns(lead)
        reasons_text = " | ".join(
            f"{r.component_key}: {r.points_awarded}/{r.max_points} ({r.explanation})"
            for r in lead.score_reasons.all()
        )
        row = [
            sanitize_excel_cell(lead.hotel.name),
            sanitize_excel_cell(pkg.package_name),
            lead.total_score,
            sanitize_excel_cell(lead.priority_tier),
            sanitize_excel_cell(lead.target_city),
            sanitize_excel_cell(lead.target_city_stop_type),
            sanitize_excel_cell(lead.overnight_classification),
            sanitize_excel_cell(lead.date_match_status),
            str(pkg.departure_date) if pkg.departure_date else "",
            str(lead.estimated_arrival_date) if lead.estimated_arrival_date else "",
            pkg.group_size if pkg.group_size is not None else "",
            sanitize_excel_cell(company),
            sanitize_excel_cell(person),
            sanitize_excel_cell(phones),
            sanitize_excel_cell(whatsapps),
            sanitize_excel_cell(emails),
            sanitize_excel_cell(lead.crm_status),
            "Yes" if lead.is_duplicate_secondary else "No",
            sanitize_excel_cell(reasons_text),
            sanitize_excel_cell(lead.advertisement.canonical_url),
        ]
        ws.append(row)

    for col_idx, col_cells in enumerate(ws.columns, start=1):
        max_len = max((len(str(c.value or "")) for c in col_cells), default=12)
        ws.column_dimensions[get_column_letter(col_idx)].width = min(max(max_len + 3, 12), 48)

    # Sheet 2: Summary KPIs
    summary_ws = wb.create_sheet(title="Summary")
    summary_ws.append(["Metric", "Value"])
    for col_idx in (1, 2):
        c = summary_ws.cell(row=1, column=col_idx)
        c.fill = header_fill
        c.font = header_font
    for key, val in summary_metrics.items():
        summary_ws.append([key.replace("_", " ").title(), sanitize_excel_cell(val)])
    summary_ws.column_dimensions["A"].width = 36
    summary_ws.column_dimensions["B"].width = 22

    wb.save(output_path)
    return len(leads)
