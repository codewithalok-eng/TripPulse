from typing import Any

from rest_framework import status
from rest_framework.exceptions import APIException
from rest_framework.response import Response
from rest_framework.views import exception_handler


class ApplicationError(APIException):
    """Base domain/application exception mapped to consistent API errors."""

    status_code = status.HTTP_400_BAD_REQUEST
    default_detail = "An application error occurred."
    default_code = "APPLICATION_ERROR"


class TenantIsolationError(ApplicationError):
    status_code = status.HTTP_403_FORBIDDEN
    default_detail = "You do not have access to this organization resource."
    default_code = "TENANT_ACCESS_DENIED"


class QuotaExceededError(ApplicationError):
    status_code = status.HTTP_429_TOO_MANY_REQUESTS
    default_detail = "Subscription quota exceeded."
    default_code = "QUOTA_EXCEEDED"


def custom_exception_handler(exc: Exception, context: dict[str, Any]) -> Response | None:
    """Wrap DRF errors into a consistent JSON envelope with request_id."""
    response = exception_handler(exc, context)
    if response is None:
        return None

    request = context.get("request")
    request_id = getattr(request, "request_id", None) if request else None

    code = getattr(exc, "default_code", "API_ERROR")
    if isinstance(exc, APIException) and hasattr(exc, "get_codes"):
        codes = exc.get_codes()
        if isinstance(codes, str):
            code = codes.upper()

    message = "Request validation failed."
    if isinstance(response.data, dict) and "detail" in response.data:
        message = str(response.data["detail"])
    elif isinstance(exc, APIException) and isinstance(exc.detail, str):
        message = exc.detail

    response.data = {
        "error": {
            "code": str(code).upper(),
            "message": message,
            "details": response.data,
            "request_id": request_id,
        }
    }
    return response
