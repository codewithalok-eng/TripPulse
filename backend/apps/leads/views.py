from uuid import UUID

from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.leads.filters import LeadMatchFilter
from apps.leads.selectors import get_lead_for_organization, list_leads_for_organization
from apps.leads.serializers import (
    LeadMatchDetailSerializer,
    LeadMatchSummarySerializer,
    RescoreHotelLeadsSerializer,
)
from apps.leads.services import rescore_leads_for_hotel
from apps.organizations.permissions import HasOrganizationPermission, IsOrganizationMember
from common.pagination import StandardPageNumberPagination


class LeadListView(APIView):
    """List tenant-scoped hotel LeadMatch opportunities with filter & pagination support."""

    permission_classes = [IsAuthenticated, IsOrganizationMember]

    @extend_schema(responses={200: LeadMatchSummarySerializer(many=True)})
    def get(self, request: Request) -> Response:
        """Return filtered LeadMatches belonging strictly to the active organization."""
        qs = list_leads_for_organization(organization=request.organization)  # type: ignore[attr-defined]
        filtered = LeadMatchFilter(request.query_params, queryset=qs).qs
        paginator = StandardPageNumberPagination()
        page = paginator.paginate_queryset(filtered, request, view=self)
        serializer = LeadMatchSummarySerializer(page if page is not None else filtered, many=True)
        if page is not None:
            return paginator.get_paginated_response(serializer.data)
        return Response(serializer.data, status=status.HTTP_200_OK)


class LeadDetailView(APIView):
    """Retrieve a single LeadMatch including score reasons, itinerary, and contacts."""

    permission_classes = [IsAuthenticated, IsOrganizationMember]

    @extend_schema(responses={200: LeadMatchDetailSerializer})
    def get(self, request: Request, lead_id: UUID) -> Response:
        lead = get_lead_for_organization(
            organization=request.organization,  # type: ignore[attr-defined]
            lead_id=lead_id,
        )
        return Response(LeadMatchDetailSerializer(lead).data, status=status.HTTP_200_OK)


class RescoreLeadsView(APIView):
    """Recalculate lead scores for a hotel after scoring weights or capacity change."""

    permission_classes = [IsAuthenticated, HasOrganizationPermission]
    required_org_permission = "hotels.manage"

    @extend_schema(request=RescoreHotelLeadsSerializer, responses={200: dict})
    def post(self, request: Request) -> Response:
        serializer = RescoreHotelLeadsSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        updated_count = rescore_leads_for_hotel(
            organization=request.organization,  # type: ignore[attr-defined]
            hotel_id=serializer.validated_data["hotel_id"],
        )
        return Response({"rescored_count": updated_count}, status=status.HTTP_200_OK)
