import django_filters

from apps.search.models import SearchJob


class SearchJobFilter(django_filters.FilterSet):
    hotel = django_filters.UUIDFilter(field_name="hotel_id")
    status = django_filters.CharFilter(field_name="status", lookup_expr="iexact")
    trigger_type = django_filters.CharFilter(field_name="trigger_type", lookup_expr="iexact")

    class Meta:
        model = SearchJob
        fields = ("hotel", "status", "trigger_type")
