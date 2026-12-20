from uuid import UUID

from drf_spectacular.utils import extend_schema
from rest_framework import serializers, status
from rest_framework.permissions import IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.analytics.selectors.super_admin import (
    get_platform_overview_metrics,
    list_all_plans,
    list_all_platform_hotels,
    list_all_sources,
    list_failed_platform_jobs,
    list_platform_organizations,
)
from apps.analytics.services.super_admin import (
    update_organization_status,
    update_source_configuration,
    update_subscription_plan,
    upsert_system_configuration,
)
from apps.core.models import SystemConfiguration
from apps.organizations.models import OrganizationStatus
from apps.sources.serializers import SourceSerializer
from apps.subscriptions.serializers import SubscriptionPlanSerializer
from common.permissions import IsSuperAdmin


class OrganizationStatusUpdateSerializer(serializers.Serializer):
    status = serializers.ChoiceField(choices=OrganizationStatus.choices)


class PlanUpdateSerializer(serializers.Serializer):
    name = serializers.CharField(max_length=100, required=False)
    max_hotels = serializers.IntegerField(min_value=1, required=False)
    monthly_search_limit = serializers.IntegerField(min_value=1, required=False)
    monthly_ai_extraction_limit = serializers.IntegerField(min_value=1, required=False)
    max_team_members = serializers.IntegerField(min_value=1, required=False)
    monthly_price_inr = serializers.DecimalField(max_digits=10, decimal_places=2, required=False)
    feature_flags = serializers.DictField(required=False)
    is_active = serializers.BooleanField(required=False)


class SourceUpdateSerializer(serializers.Serializer):
    is_active = serializers.BooleanField(required=False)
    respects_robots_txt = serializers.BooleanField(required=False)
    rate_limit_config = serializers.DictField(required=False)


class SystemConfigUpsertSerializer(serializers.Serializer):
    key = serializers.CharField(max_length=120)
    value = serializers.JSONField()
    description = serializers.CharField(required=False, allow_blank=True, default="")


class SystemConfigSerializer(serializers.ModelSerializer):
    class Meta:
        model = SystemConfiguration
        fields = ("id", "key", "value", "description", "updated_at")


class SuperAdminOverviewView(APIView):
    permission_classes = [IsAuthenticated, IsSuperAdmin]

    @extend_schema(responses={200: dict})
    def get(self, request: Request) -> Response:
        return Response(get_platform_overview_metrics(), status=status.HTTP_200_OK)


class SuperAdminOrganizationsView(APIView):
    permission_classes = [IsAuthenticated, IsSuperAdmin]

    def get(self, request: Request) -> Response:
        return Response(list_platform_organizations(), status=status.HTTP_200_OK)


class SuperAdminOrganizationStatusView(APIView):
    permission_classes = [IsAuthenticated, IsSuperAdmin]

    def patch(self, request: Request, organization_id: UUID) -> Response:
        serializer = OrganizationStatusUpdateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        org = update_organization_status(
            actor=request.user,  # type: ignore[arg-type]
            organization_id=organization_id,
            new_status=serializer.validated_data["status"],
        )
        return Response({"id": str(org.id), "status": org.status}, status=status.HTTP_200_OK)


class SuperAdminHotelsView(APIView):
    permission_classes = [IsAuthenticated, IsSuperAdmin]

    def get(self, request: Request) -> Response:
        return Response(list_all_platform_hotels(), status=status.HTTP_200_OK)


class SuperAdminPlansView(APIView):
    permission_classes = [IsAuthenticated, IsSuperAdmin]

    @extend_schema(responses={200: SubscriptionPlanSerializer(many=True)})
    def get(self, request: Request) -> Response:
        return Response(
            SubscriptionPlanSerializer(list_all_plans(), many=True).data,
            status=status.HTTP_200_OK,
        )


class SuperAdminPlanDetailView(APIView):
    permission_classes = [IsAuthenticated, IsSuperAdmin]

    @extend_schema(request=PlanUpdateSerializer, responses={200: SubscriptionPlanSerializer})
    def patch(self, request: Request, plan_id: UUID) -> Response:
        serializer = PlanUpdateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        plan = update_subscription_plan(
            actor=request.user,  # type: ignore[arg-type]
            plan_id=plan_id,
            **serializer.validated_data,
        )
        return Response(SubscriptionPlanSerializer(plan).data, status=status.HTTP_200_OK)


class SuperAdminSourcesView(APIView):
    permission_classes = [IsAuthenticated, IsSuperAdmin]

    @extend_schema(responses={200: SourceSerializer(many=True)})
    def get(self, request: Request) -> Response:
        return Response(
            SourceSerializer(list_all_sources(), many=True).data,
            status=status.HTTP_200_OK,
        )


class SuperAdminSourceDetailView(APIView):
    permission_classes = [IsAuthenticated, IsSuperAdmin]

    @extend_schema(request=SourceUpdateSerializer, responses={200: SourceSerializer})
    def patch(self, request: Request, source_id: UUID) -> Response:
        serializer = SourceUpdateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        source = update_source_configuration(
            actor=request.user,  # type: ignore[arg-type]
            source_id=source_id,
            **serializer.validated_data,
        )
        return Response(SourceSerializer(source).data, status=status.HTTP_200_OK)


class SuperAdminFailedJobsView(APIView):
    permission_classes = [IsAuthenticated, IsSuperAdmin]

    def get(self, request: Request) -> Response:
        return Response(list_failed_platform_jobs(), status=status.HTTP_200_OK)


class SuperAdminSystemConfigView(APIView):
    permission_classes = [IsAuthenticated, IsSuperAdmin]

    @extend_schema(responses={200: SystemConfigSerializer(many=True)})
    def get(self, request: Request) -> Response:
        configs = SystemConfiguration.objects.all()
        return Response(SystemConfigSerializer(configs, many=True).data, status=status.HTTP_200_OK)

    @extend_schema(request=SystemConfigUpsertSerializer, responses={200: SystemConfigSerializer})
    def put(self, request: Request) -> Response:
        serializer = SystemConfigUpsertSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        cfg = upsert_system_configuration(
            actor=request.user,  # type: ignore[arg-type]
            **serializer.validated_data,
        )
        return Response(SystemConfigSerializer(cfg).data, status=status.HTTP_200_OK)
