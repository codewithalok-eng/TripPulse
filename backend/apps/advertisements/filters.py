import django_filters

from apps.advertisements.models import Advertisement


class AdvertisementFilter(django_filters.FilterSet):
    availability_status = django_filters.CharFilter(
        field_name="availability_status", lookup_expr="iexact"
    )
    source_domain = django_filters.CharFilter(field_name="source_domain", lookup_expr="iexact")
    search_job = django_filters.UUIDFilter(field_name="search_results__search_job_id")
    q = django_filters.CharFilter(field_name="canonical_url", lookup_expr="icontains")

    class Meta:
        model = Advertisement
        fields = ("availability_status", "source_domain", "search_job", "q")
