from uuid import UUID

from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.crm.selectors import get_sales_performance_report, list_lead_activities
from apps.crm.serializers import (
    LeadActivityCreateSerializer,
    LeadActivitySerializer,
    LeadAssignmentSerializer,
    LeadAssignRequestSerializer,
    LeadStatusUpdateSerializer,
    SalesPerformanceRowSerializer,
)
from apps.crm.services import assign_lead, log_lead_activity, update_lead_status
from apps.hotels.selectors import get_hotel_for_organization
from apps.leads.serializers import LeadMatchDetailSerializer
from apps.organizations.permissions import HasOrganizationPermission, IsOrganizationMember


class LeadStatusUpdateView(APIView):
    permission_classes = [IsAuthenticated, HasOrganizationPermission]
    required_org_permission = "crm.manage"

    @extend_schema(request=LeadStatusUpdateSerializer, responses={200: LeadMatchDetailSerializer})
    def patch(self, request: Request, lead_id: UUID) -> Response:
        serializer = LeadStatusUpdateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        lead = update_lead_status(
            organization=request.organization,  # type: ignore[attr-defined]
            lead_id=lead_id,
            actor=request.user,  # type: ignore[arg-type]
            new_status=serializer.validated_data["crm_status"],
            notes=serializer.validated_data["notes"],
            booking_value=serializer.validated_data["booking_value"],
        )
        return Response(LeadMatchDetailSerializer(lead).data, status=status.HTTP_200_OK)


class LeadAssignView(APIView):
    permission_classes = [IsAuthenticated, HasOrganizationPermission]
    required_org_permission = "leads.assign"

    @extend_schema(request=LeadAssignRequestSerializer, responses={200: LeadAssignmentSerializer})
    def post(self, request: Request, lead_id: UUID) -> Response:
        serializer = LeadAssignRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        assignment = assign_lead(
            organization=request.organization,  # type: ignore[attr-defined]
            lead_id=lead_id,
            assignee_user_id=serializer.validated_data["assigned_to"],
            assigned_by=request.user,  # type: ignore[arg-type]
        )
        return Response(LeadAssignmentSerializer(assignment).data, status=status.HTTP_200_OK)


class LeadActivityListCreateView(APIView):
    def get_permissions(self):
        if self.request.method == "POST":
            return [IsAuthenticated(), HasOrganizationPermission("crm.manage")]
        return [IsAuthenticated(), IsOrganizationMember()]

    @extend_schema(responses={200: LeadActivitySerializer(many=True)})
    def get(self, request: Request, lead_id: UUID) -> Response:
        activities = list_lead_activities(
            organization=request.organization,  # type: ignore[attr-defined]
            lead_id=lead_id,
        )
        return Response(LeadActivitySerializer(activities, many=True).data, status=status.HTTP_200_OK)

    @extend_schema(request=LeadActivityCreateSerializer, responses={201: LeadActivitySerializer})
    def post(self, request: Request, lead_id: UUID) -> Response:
        serializer = LeadActivityCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        activity = log_lead_activity(
            organization=request.organization,  # type: ignore[attr-defined]
            lead_id=lead_id,
            actor=request.user,  # type: ignore[arg-type]
            **serializer.validated_data,
        )
        return Response(LeadActivitySerializer(activity).data, status=status.HTTP_201_CREATED)


class SalesPerformanceView(APIView):
    permission_classes = [IsAuthenticated, IsOrganizationMember]

    @extend_schema(responses={200: SalesPerformanceRowSerializer(many=True)})
    def get(self, request: Request) -> Response:
        hotel_raw = request.query_params.get("hotel")
        hotel_id: UUID | None = None
        if hotel_raw:
            try:
                hotel_id = UUID(hotel_raw)
            except ValueError as exc:
                raise ValidationError({"hotel": ["Invalid hotel UUID."]}) from exc
            get_hotel_for_organization(
                organization=request.organization,  # type: ignore[attr-defined]
                hotel_id=hotel_id,
            )

        rows = get_sales_performance_report(
            organization=request.organization,  # type: ignore[attr-defined]
            hotel_id=hotel_id,
        )
        return Response(SalesPerformanceRowSerializer(rows, many=True).data, status=status.HTTP_200_OK)
