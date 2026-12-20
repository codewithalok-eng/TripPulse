from uuid import UUID

from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.organizations.permissions import HasOrganizationPermission, IsOrganizationMember
from apps.organizations.selectors import (
    get_user_memberships,
    list_organization_invitations,
    list_organization_members,
)
from apps.organizations.serializers import (
    InvitationAcceptSerializer,
    InvitationCreateSerializer,
    InvitationSerializer,
    MembershipUpdateSerializer,
    MyOrganizationMembershipSerializer,
    OrganizationCreateSerializer,
    OrganizationMembershipSerializer,
    OrganizationSerializer,
    OrganizationUpdateSerializer,
)
from apps.organizations.services import (
    accept_invitation,
    create_organization,
    invite_member,
    update_membership,
    update_organization,
)


class MyOrganizationsView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(responses={200: MyOrganizationMembershipSerializer(many=True)})
    def get(self, request: Request) -> Response:
        memberships = get_user_memberships(request.user)  # type: ignore[arg-type]
        return Response(
            MyOrganizationMembershipSerializer(memberships, many=True).data,
            status=status.HTTP_200_OK,
        )


class OrganizationListCreateView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(responses={200: MyOrganizationMembershipSerializer(many=True)})
    def get(self, request: Request) -> Response:
        memberships = get_user_memberships(request.user)  # type: ignore[arg-type]
        return Response(
            MyOrganizationMembershipSerializer(memberships, many=True).data,
            status=status.HTTP_200_OK,
        )

    @extend_schema(request=OrganizationCreateSerializer, responses={201: OrganizationSerializer})
    def post(self, request: Request) -> Response:
        serializer = OrganizationCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        org, _ = create_organization(
            creator=request.user,  # type: ignore[arg-type]
            **serializer.validated_data,
        )
        return Response(OrganizationSerializer(org).data, status=status.HTTP_201_CREATED)


class OrganizationDetailView(APIView):
    permission_classes = [IsAuthenticated, IsOrganizationMember]

    @extend_schema(responses={200: OrganizationSerializer})
    def get(self, request: Request, organization_id: UUID) -> Response:
        return Response(
            OrganizationSerializer(request.organization).data,  # type: ignore[attr-defined]
            status=status.HTTP_200_OK,
        )

    @extend_schema(request=OrganizationUpdateSerializer, responses={200: OrganizationSerializer})
    def patch(self, request: Request, organization_id: UUID) -> Response:
        serializer = OrganizationUpdateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        org = update_organization(
            actor=request.user,  # type: ignore[arg-type]
            organization=request.organization,  # type: ignore[attr-defined]
            **serializer.validated_data,
        )
        return Response(OrganizationSerializer(org).data, status=status.HTTP_200_OK)


class OrganizationMemberListView(APIView):
    permission_classes = [IsAuthenticated, IsOrganizationMember]

    @extend_schema(responses={200: OrganizationMembershipSerializer(many=True)})
    def get(self, request: Request, organization_id: UUID) -> Response:
        members = list_organization_members(organization=request.organization)  # type: ignore[attr-defined]
        return Response(
            OrganizationMembershipSerializer(members, many=True).data,
            status=status.HTTP_200_OK,
        )


class OrganizationMemberDetailView(APIView):
    permission_classes = [IsAuthenticated, HasOrganizationPermission]
    required_org_permission = "members.manage"

    @extend_schema(request=MembershipUpdateSerializer, responses={200: OrganizationMembershipSerializer})
    def patch(self, request: Request, organization_id: UUID, member_id: UUID) -> Response:
        serializer = MembershipUpdateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        membership = update_membership(
            actor=request.user,  # type: ignore[arg-type]
            organization=request.organization,  # type: ignore[attr-defined]
            membership_id=member_id,
            **serializer.validated_data,
        )
        return Response(
            OrganizationMembershipSerializer(membership).data,
            status=status.HTTP_200_OK,
        )


class OrganizationInvitationListCreateView(APIView):
    permission_classes = [IsAuthenticated, HasOrganizationPermission]
    required_org_permission = "members.manage"

    @extend_schema(responses={200: InvitationSerializer(many=True)})
    def get(self, request: Request, organization_id: UUID) -> Response:
        invitations = list_organization_invitations(organization=request.organization)  # type: ignore[attr-defined]
        return Response(
            InvitationSerializer(invitations, many=True).data,
            status=status.HTTP_200_OK,
        )

    @extend_schema(request=InvitationCreateSerializer, responses={201: InvitationSerializer})
    def post(self, request: Request, organization_id: UUID) -> Response:
        serializer = InvitationCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        invitation = invite_member(
            actor=request.user,  # type: ignore[arg-type]
            organization=request.organization,  # type: ignore[attr-defined]
            **serializer.validated_data,
        )
        return Response(InvitationSerializer(invitation).data, status=status.HTTP_201_CREATED)


class AcceptInvitationView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(request=InvitationAcceptSerializer, responses={200: OrganizationMembershipSerializer})
    def post(self, request: Request) -> Response:
        serializer = InvitationAcceptSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        membership = accept_invitation(
            user=request.user,  # type: ignore[arg-type]
            token=serializer.validated_data["token"],
        )
        return Response(
            OrganizationMembershipSerializer(membership).data,
            status=status.HTTP_200_OK,
        )
