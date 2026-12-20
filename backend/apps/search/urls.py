from django.urls import path

from .views import SearchJobCancelView, SearchJobDetailView, SearchJobListCreateView

app_name = "search"

urlpatterns = [
    path("", SearchJobListCreateView.as_view(), name="search-job-list-create"),
    path("<uuid:job_id>/", SearchJobDetailView.as_view(), name="search-job-detail"),
    path("<uuid:job_id>/cancel/", SearchJobCancelView.as_view(), name="search-job-cancel"),
]
