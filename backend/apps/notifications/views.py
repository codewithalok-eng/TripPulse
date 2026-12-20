from uuid import UUID

from drf_spectacular.utils import extend_schema
from rest_framework import serializers, status
from rest_framework.permissions import IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.notifications.models import Notification
from apps.notifications.services import mark_notification_read
from apps.organizations.permissions import IsOrganizationMember


class NotificationSerializer(serializers.ModelSerializer):
    class Meta:
        model = Notification
        fields = (
            "id",
            "category",
            "channel",
            "title",
            "body",
            "is_read",
            "read_at",
            "metadata",
            "created_at",
        )
        read_only_fields = fields


class NotificationListView(APIView):
    permission_classes = [IsAuthenticated, IsOrganizationMember]

    @extend_schema(responses={200: NotificationSerializer(many=True)})
    def get(self, request: Request) -> Response:
        qs = Notification.objects.for_organization(request.organization.id).filter(  # type: ignore[attr-defined]
            recipient=request.user
        )
        if request.query_params.get("unread_only") == "true":
            qs = qs.filter(is_read=False)
        return Response(NotificationSerializer(qs[:50], many=True).data, status=status.HTTP_200_OK)


class NotificationMarkReadView(APIView):
    permission_classes = [IsAuthenticated, IsOrganizationMember]

    @extend_schema(responses={200: NotificationSerializer})
    def post(self, request: Request, notification_id: UUID) -> Response:
        notif = mark_notification_read(
            organization=request.organization,  # type: ignore[attr-defined]
            user=request.user,  # type: ignore[arg-type]
            notification_id=notification_id,
        )
        return Response(NotificationSerializer(notif).data, status=status.HTTP_200_OK)
