from django.contrib import admin
from django.urls import include, path
from drf_spectacular.views import (
    SpectacularAPIView,
    SpectacularRedocView,
    SpectacularSwaggerView,
)

urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/v1/schema/", SpectacularAPIView.as_view(), name="api-schema"),
    path("api/v1/docs/", SpectacularSwaggerView.as_view(url_name="api-schema"), name="api-docs"),
    path("api/v1/redoc/", SpectacularRedocView.as_view(url_name="api-schema"), name="api-redoc"),
    path("api/v1/", include("apps.core.urls")),
    path("api/v1/auth/", include("apps.accounts.urls")),
    path("api/v1/organizations/", include("apps.organizations.urls")),
    path("api/v1/hotels/", include("apps.hotels.urls")),
    path("api/v1/sources/", include("apps.sources.urls")),
    path("api/v1/search-jobs/", include("apps.search.urls")),
    path("api/v1/advertisements/", include("apps.advertisements.urls")),
    path("api/v1/travel-intelligence/", include("apps.travel_intelligence.urls")),
    path("api/v1/route-intelligence/", include("apps.route_intelligence.urls")),
    path("api/v1/lead-scoring/", include("apps.lead_scoring.urls")),
    path("api/v1/leads/", include("apps.leads.urls")),
    path("api/v1/crm/", include("apps.crm.urls")),
    path("api/v1/reports/", include("apps.reports.urls")),
    path("api/v1/subscriptions/", include("apps.subscriptions.urls")),
    path("api/v1/audit/", include("apps.audit.urls")),
    path("api/v1/notifications/", include("apps.notifications.urls")),
    path("api/v1/super-admin/", include("apps.analytics.urls")),
]
