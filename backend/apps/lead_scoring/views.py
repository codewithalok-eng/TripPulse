from uuid import UUID

from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.hotels.selectors import get_hotel_for_organization
from apps.lead_scoring.serializers import (
    LeadScoringConfigSerializer,
    LeadScoringConfigUpsertSerializer,
)
from apps.lead_scoring.services import get_effective_scoring_config, upsert_scoring_config
from apps.organizations.permissions import HasOrganizationPermission, IsOrganizationMember


class OrgDefaultScoringConfigView(APIView):
    def get_permissions(self):
        if self.request.method == "PUT":
            return [IsAuthenticated(), HasOrganizationPermission("hotels.manage")]
        return [IsAuthenticated(), IsOrganizationMember()]

    @extend_schema(responses={200: LeadScoringConfigSerializer})
    def get(self, request: Request) -> Response:
        cfg = get_effective_scoring_config(organization=request.organization)  # type: ignore[attr-defined]
        return Response(LeadScoringConfigSerializer(cfg).data, status=status.HTTP_200_OK)

    @extend_schema(
        request=LeadScoringConfigUpsertSerializer,
        responses={200: LeadScoringConfigSerializer},
    )
    def put(self, request: Request) -> Response:
        serializer = LeadScoringConfigUpsertSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        cfg = upsert_scoring_config(
            organization=request.organization,  # type: ignore[attr-defined]
            hotel=None,
            **serializer.validated_data,
        )
        return Response(LeadScoringConfigSerializer(cfg).data, status=status.HTTP_200_OK)


class HotelScoringConfigView(APIView):
    def get_permissions(self):
        if self.request.method == "PUT":
            return [IsAuthenticated(), HasOrganizationPermission("hotels.manage")]
        return [IsAuthenticated(), IsOrganizationMember()]

    @extend_schema(responses={200: LeadScoringConfigSerializer})
    def get(self, request: Request, hotel_id: UUID) -> Response:
        hotel = get_hotel_for_organization(
            organization=request.organization,  # type: ignore[attr-defined]
            hotel_id=hotel_id,
        )
        cfg = get_effective_scoring_config(
            organization=request.organization,  # type: ignore[attr-defined]
            hotel=hotel,
        )
        return Response(LeadScoringConfigSerializer(cfg).data, status=status.HTTP_200_OK)

    @extend_schema(
        request=LeadScoringConfigUpsertSerializer,
        responses={200: LeadScoringConfigSerializer},
    )
    def put(self, request: Request, hotel_id: UUID) -> Response:
        serializer = LeadScoringConfigUpsertSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        hotel = get_hotel_for_organization(
            organization=request.organization,  # type: ignore[attr-defined]
            hotel_id=hotel_id,
        )
        cfg = upsert_scoring_config(
            organization=request.organization,  # type: ignore[attr-defined]
            hotel=hotel,
            **serializer.validated_data,
        )
        return Response(LeadScoringConfigSerializer(cfg).data, status=status.HTTP_200_OK)
