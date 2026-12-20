from rest_framework.pagination import PageNumberPagination


class StandardPageNumberPagination(PageNumberPagination):
    """Default pagination across /api/v1/ list endpoints."""

    page_size = 25
    page_size_query_param = "page_size"
    max_page_size = 100
