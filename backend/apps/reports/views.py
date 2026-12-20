from datetime import date
from pathlib import Path
from uuid import UUID

from django.conf import settings
from django.http import FileResponse
from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.exceptions import NotFound, ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.analytics.selectors import (
    get_daily_summary_report,
    get_hotel_wise_report,
    get_organization_overview_metrics,
)
from apps.hotels.selectors import get_hotel_for_organization
from apps.organizations.permissions import HasOrganizationPermission, IsOrganizationMember
from apps.reports.models import ExportJobStatus
from apps.reports.selectors import (
    get_export_job_for_organization,
    list_export_jobs_for_organization,
)
from apps.reports.serializers import (
    DailySummaryRowSerializer,
    HotelWiseReportRowSerializer,
    OverviewSummarySerializer,
    ReportExportCreateSerializer,
    ReportExportJobSerializer,
)
from apps.reports.services import create_export_job
from common.pagination import StandardPageNumberPagination


def _parse_optional_uuid(raw: str | None) -> UUID | None:
    if not raw:
        return None
    try:
        return UUID(raw)
    except ValueError as exc:
        raise ValidationError({"hotel": ["Invalid hotel UUID."]}) from exc


def _parse_optional_date(raw: str | None, field_name: str) -> date | None:
    if not raw:
        return None
    try:
        return date.fromisoformat(raw)
    except ValueError as exc:
        raise ValidationError({field_name: ["Expected ISO date YYYY-MM-DD."]}) from exc


class ReportsSummaryView(APIView):
    permission_classes = [IsAuthenticated, IsOrganizationMember]

    @extend_schema(responses={200: OverviewSummarySerializer})
    def get(self, request: Request) -> Response:
        hotel_id = _parse_optional_uuid(request.query_params.get("hotel"))
        if hotel_id is not None:
            get_hotel_for_organization(
                organization=request.organization,  # type: ignore[attr-defined]
                hotel_id=hotel_id,
            )
        date_from = _parse_optional_date(request.query_params.get("date_from"), "date_from")
        date_to = _parse_optional_date(request.query_params.get("date_to"), "date_to")
        metrics = get_organization_overview_metrics(
            organization=request.organization,  # type: ignore[attr-defined]
            hotel_id=hotel_id,
            date_from=date_from,
            date_to=date_to,
        )
        return Response(OverviewSummarySerializer(metrics).data, status=status.HTTP_200_OK)


class HotelWiseReportView(APIView):
    permission_classes = [IsAuthenticated, IsOrganizationMember]

    @extend_schema(responses={200: HotelWiseReportRowSerializer(many=True)})
    def get(self, request: Request) -> Response:
        date_from = _parse_optional_date(request.query_params.get("date_from"), "date_from")
        date_to = _parse_optional_date(request.query_params.get("date_to"), "date_to")
        rows = get_hotel_wise_report(
            organization=request.organization,  # type: ignore[attr-defined]
            date_from=date_from,
            date_to=date_to,
        )
        return Response(HotelWiseReportRowSerializer(rows, many=True).data, status=status.HTTP_200_OK)


class DailySummaryReportView(APIView):
    permission_classes = [IsAuthenticated, IsOrganizationMember]

    @extend_schema(responses={200: DailySummaryRowSerializer(many=True)})
    def get(self, request: Request) -> Response:
        hotel_id = _parse_optional_uuid(request.query_params.get("hotel"))
        if hotel_id is not None:
            get_hotel_for_organization(
                organization=request.organization,  # type: ignore[attr-defined]
                hotel_id=hotel_id,
            )
        days_raw = request.query_params.get("days", "30")
        try:
            days = min(max(int(days_raw), 1), 365)
        except ValueError as exc:
            raise ValidationError({"days": ["Days must be an integer."]}) from exc

        rows = get_daily_summary_report(
            organization=request.organization,  # type: ignore[attr-defined]
            hotel_id=hotel_id,
            days=days,
        )
        return Response(DailySummaryRowSerializer(rows, many=True).data, status=status.HTTP_200_OK)


class ReportExportListCreateView(APIView):
    def get_permissions(self):
        if self.request.method == "POST":
            return [IsAuthenticated(), HasOrganizationPermission("reports.export")]
        return [IsAuthenticated(), IsOrganizationMember()]

    @extend_schema(responses={200: ReportExportJobSerializer(many=True)})
    def get(self, request: Request) -> Response:
        qs = list_export_jobs_for_organization(organization=request.organization)  # type: ignore[attr-defined]
        paginator = StandardPageNumberPagination()
        page = paginator.paginate_queryset(qs, request, view=self)
        serializer = ReportExportJobSerializer(page if page is not None else qs, many=True)
        if page is not None:
            return paginator.get_paginated_response(serializer.data)
        return Response(serializer.data, status=status.HTTP_200_OK)

    @extend_schema(
        request=ReportExportCreateSerializer,
        responses={201: ReportExportJobSerializer},
    )
    def post(self, request: Request) -> Response:
        serializer = ReportExportCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        job = create_export_job(
            organization=request.organization,  # type: ignore[attr-defined]
            requested_by=request.user,  # type: ignore[arg-type]
            filters_payload=serializer.validated_data,
        )
        return Response(ReportExportJobSerializer(job).data, status=status.HTTP_201_CREATED)


class ReportExportDetailView(APIView):
    permission_classes = [IsAuthenticated, IsOrganizationMember]

    @extend_schema(responses={200: ReportExportJobSerializer})
    def get(self, request: Request, export_id: UUID) -> Response:
        job = get_export_job_for_organization(
            organization=request.organization,  # type: ignore[attr-defined]
            export_id=export_id,
        )
        return Response(ReportExportJobSerializer(job).data, status=status.HTTP_200_OK)


class ReportExportDownloadView(APIView):
    permission_classes = [IsAuthenticated, HasOrganizationPermission]
    required_org_permission = "reports.export"

    def get(self, request: Request, export_id: UUID) -> FileResponse:
        job = get_export_job_for_organization(
            organization=request.organization,  # type: ignore[attr-defined]
            export_id=export_id,
        )
        if job.status != ExportJobStatus.COMPLETED or not job.file_path:
            raise NotFound("Export file is not ready yet.")

        allowed_root = (Path(settings.MEDIA_ROOT).resolve() / "exports" / str(job.organization_id)).resolve()
        target_path = Path(job.file_path).resolve()
        if not str(target_path).startswith(str(allowed_root)) or not target_path.exists():
            raise NotFound("Export file not found.")

        return FileResponse(
            target_path.open("rb"),
            as_attachment=True,
            filename=job.file_name or f"{job.id}.xlsx",
            content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )
