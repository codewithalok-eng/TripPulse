from django.urls import path

from .views import (
    AcceptInvitationView,
    MyOrganizationsView,
    OrganizationDetailView,
    OrganizationInvitationListCreateView,
    OrganizationListCreateView,
    OrganizationMemberDetailView,
    OrganizationMemberListView,
)

app_name = "organizations"

urlpatterns = [
    path("", OrganizationListCreateView.as_view(), name="organization-list-create"),
    path("me/", MyOrganizationsView.as_view(), name="my-organizations"),
    path("invitations/accept/", AcceptInvitationView.as_view(), name="accept-invitation"),
    path("<uuid:organization_id>/", OrganizationDetailView.as_view(), name="organization-detail"),
    path(
        "<uuid:organization_id>/members/",
        OrganizationMemberListView.as_view(),
        name="organization-members",
    ),
    path(
        "<uuid:organization_id>/members/<uuid:member_id>/",
        OrganizationMemberDetailView.as_view(),
        name="organization-member-detail",
    ),
    path(
        "<uuid:organization_id>/invitations/",
        OrganizationInvitationListCreateView.as_view(),
        name="organization-invitations",
    ),
]
