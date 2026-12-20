from django.urls import path

from .views import SalesPerformanceView

app_name = "crm"

urlpatterns = [
    path("performance/", SalesPerformanceView.as_view(), name="sales-performance"),
]
