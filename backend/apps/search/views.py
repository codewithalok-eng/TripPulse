from uuid import UUID

from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.organizations.permissions import HasOrganizationPermission, IsOrganizationMember
from apps.search.filters import SearchJobFilter
from apps.search.models import SearchTriggerType
from apps.search.selectors import (
    get_search_job_for_organization,
    list_search_jobs_for_organization,
)
from apps.search.serializers import (
    SearchJobCreateSerializer,
    SearchJobDetailSerializer,
    SearchJobSummarySerializer,
)
from apps.search.services import cancel_search_job, create_and_dispatch_search_job
from common.pagination import StandardPageNumberPagination


class SearchJobListCreateView(APIView):
    """List tenant SearchJobs or dispatch a new Web/Social discovery run."""

    def get_permissions(self):
        # Any active org member may inspect search history; triggering requires `search.manage`.
        if self.request.method == "POST":
            return [IsAuthenticated(), HasOrganizationPermission("search.manage")]
        return [IsAuthenticated(), IsOrganizationMember()]

    @extend_schema(responses={200: SearchJobSummarySerializer(many=True)})
    def get(self, request: Request) -> Response:
        """Return paginated SearchJobs scoped to the active organization."""
        qs = list_search_jobs_for_organization(organization=request.organization)  # type: ignore[attr-defined]
        filtered = SearchJobFilter(request.query_params, queryset=qs).qs
        paginator = StandardPageNumberPagination()
        page = paginator.paginate_queryset(filtered, request, view=self)
        serializer = SearchJobSummarySerializer(page if page is not None else filtered, many=True)
        if page is not None:
            return paginator.get_paginated_response(serializer.data)
        return Response(serializer.data, status=status.HTTP_200_OK)

    @extend_schema(request=SearchJobCreateSerializer, responses={201: SearchJobDetailSerializer})
    def post(self, request: Request) -> Response:
        """Create a quota-checked SearchJob (idempotent via Idempotency-Key header)."""
        serializer = SearchJobCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        idem_key = request.headers.get("Idempotency-Key", "")
        job = create_and_dispatch_search_job(
            organization=request.organization,  # type: ignore[attr-defined]
            hotel_id=serializer.validated_data["hotel_id"],
            triggered_by=request.user,  # type: ignore[arg-type]
            trigger_type=SearchTriggerType.MANUAL,
            source_codes=serializer.validated_data["source_codes"] or None,
            max_queries=serializer.validated_data["max_queries"],
            idempotency_key=idem_key,
        )
        full_job = get_search_job_for_organization(
            organization=request.organization,  # type: ignore[attr-defined]
            job_id=job.id,
        )
        return Response(SearchJobDetailSerializer(full_job).data, status=status.HTTP_201_CREATED)


class SearchJobDetailView(APIView):
    permission_classes = [IsAuthenticated, IsOrganizationMember]

    @extend_schema(responses={200: SearchJobDetailSerializer})
    def get(self, request: Request, job_id: UUID) -> Response:
        job = get_search_job_for_organization(
            organization=request.organization,  # type: ignore[attr-defined]
            job_id=job_id,
        )
        return Response(SearchJobDetailSerializer(job).data, status=status.HTTP_200_OK)


class SearchJobCancelView(APIView):
    permission_classes = [IsAuthenticated, HasOrganizationPermission]
    required_org_permission = "search.manage"

    @extend_schema(responses={200: SearchJobSummarySerializer})
    def post(self, request: Request, job_id: UUID) -> Response:
        job = cancel_search_job(
            organization=request.organization,  # type: ignore[attr-defined]
            job_id=job_id,
        )
        return Response(SearchJobSummarySerializer(job).data, status=status.HTTP_200_OK)
