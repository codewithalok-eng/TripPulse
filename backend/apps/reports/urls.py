from django.urls import path

from .views import (
    DailySummaryReportView,
    HotelWiseReportView,
    ReportExportDetailView,
    ReportExportDownloadView,
    ReportExportListCreateView,
    ReportsSummaryView,
)

app_name = "reports"

urlpatterns = [
    path("summary/", ReportsSummaryView.as_view(), name="reports-summary"),
    path("hotels/", HotelWiseReportView.as_view(), name="reports-hotels"),
    path("daily/", DailySummaryReportView.as_view(), name="reports-daily"),
    path("export/", ReportExportListCreateView.as_view(), name="reports-export"),
    path("export/<uuid:export_id>/", ReportExportDetailView.as_view(), name="reports-export-detail"),
    path(
        "export/<uuid:export_id>/download/",
        ReportExportDownloadView.as_view(),
        name="reports-export-download",
    ),
]
