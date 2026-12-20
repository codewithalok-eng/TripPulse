import uuid

from django.http import HttpRequest, HttpResponse
from django.utils.deprecation import MiddlewareMixin


class RequestIDMiddleware(MiddlewareMixin):
    """Attach a unique X-Request-ID to every request and response for log correlation."""

    header_name = "HTTP_X_REQUEST_ID"
    response_header = "X-Request-ID"

    def process_request(self, request: HttpRequest) -> None:
        # Preserve upstream proxy/client correlation ID when provided, else generate one.
        request_id = request.META.get(self.header_name) or f"req_{uuid.uuid4().hex[:16]}"
        request.request_id = request_id  # type: ignore[attr-defined]

    def process_response(self, request: HttpRequest, response: HttpResponse) -> HttpResponse:
        request_id = getattr(request, "request_id", None)
        if request_id:
            response[self.response_header] = request_id
        return response
