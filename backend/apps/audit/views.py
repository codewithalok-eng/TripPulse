from drf_spectacular.utils import extend_schema
from rest_framework import serializers, status
from rest_framework.permissions import IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.audit.models import AuditLog
from apps.organizations.permissions import HasOrganizationPermission
from common.pagination import StandardPageNumberPagination


class AuditLogSerializer(serializers.ModelSerializer):
    actor_email = serializers.EmailField(source="actor.email", read_only=True, default="")
    organization_name = serializers.CharField(
        source="organization.name", read_only=True, default=""
    )

    class Meta:
        model = AuditLog
        fields = (
            "id",
            "organization",
            "organization_name",
            "actor_email",
            "action",
            "entity_type",
            "entity_id",
            "changes",
            "created_at",
        )
        read_only_fields = fields


class AuditLogListView(APIView):
    def get_permissions(self):
        return [IsAuthenticated()]

    @extend_schema(responses={200: AuditLogSerializer(many=True)})
    def get(self, request: Request) -> Response:
        if getattr(request.user, "is_super_admin", False) and not request.headers.get(
            "X-Organization-ID"
        ):
            qs = AuditLog.objects.select_related("actor", "organization").all()
        else:
            perm = HasOrganizationPermission("org.manage")
            if not perm.has_permission(request, self):
                return Response(status=status.HTTP_403_FORBIDDEN)
            qs = AuditLog.objects.filter(organization=request.organization).select_related(  # type: ignore[attr-defined]
                "actor", "organization"
            )

        paginator = StandardPageNumberPagination()
        page = paginator.paginate_queryset(qs, request, view=self)
        serializer = AuditLogSerializer(page if page is not None else qs, many=True)
        if page is not None:
            return paginator.get_paginated_response(serializer.data)
        return Response(serializer.data, status=status.HTTP_200_OK)
