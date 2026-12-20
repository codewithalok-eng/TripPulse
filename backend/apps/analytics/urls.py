from django.urls import path

from .views import (
    SuperAdminFailedJobsView,
    SuperAdminHotelsView,
    SuperAdminOrganizationStatusView,
    SuperAdminOrganizationsView,
    SuperAdminOverviewView,
    SuperAdminPlanDetailView,
    SuperAdminPlansView,
    SuperAdminSourceDetailView,
    SuperAdminSourcesView,
    SuperAdminSystemConfigView,
)

app_name = "super_admin"

urlpatterns = [
    path("overview/", SuperAdminOverviewView.as_view(), name="overview"),
    path("organizations/", SuperAdminOrganizationsView.as_view(), name="organizations"),
    path(
        "organizations/<uuid:organization_id>/status/",
        SuperAdminOrganizationStatusView.as_view(),
        name="organization-status",
    ),
    path("hotels/", SuperAdminHotelsView.as_view(), name="hotels"),
    path("plans/", SuperAdminPlansView.as_view(), name="plans"),
    path("plans/<uuid:plan_id>/", SuperAdminPlanDetailView.as_view(), name="plan-detail"),
    path("sources/", SuperAdminSourcesView.as_view(), name="sources"),
    path("sources/<uuid:source_id>/", SuperAdminSourceDetailView.as_view(), name="source-detail"),
    path("failed-jobs/", SuperAdminFailedJobsView.as_view(), name="failed-jobs"),
    path("system-configs/", SuperAdminSystemConfigView.as_view(), name="system-configs"),
]
