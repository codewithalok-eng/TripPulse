from django.urls import path

from apps.crm.views import LeadActivityListCreateView, LeadAssignView, LeadStatusUpdateView

from .views import LeadDetailView, LeadListView, RescoreLeadsView

app_name = "leads"

urlpatterns = [
    path("", LeadListView.as_view(), name="lead-list"),
    path("rescore/", RescoreLeadsView.as_view(), name="lead-rescore"),
    path("<uuid:lead_id>/", LeadDetailView.as_view(), name="lead-detail"),
    path("<uuid:lead_id>/status/", LeadStatusUpdateView.as_view(), name="lead-status-update"),
    path("<uuid:lead_id>/assign/", LeadAssignView.as_view(), name="lead-assign"),
    path(
        "<uuid:lead_id>/activities/",
        LeadActivityListCreateView.as_view(),
        name="lead-activities",
    ),
]
