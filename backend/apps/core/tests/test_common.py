import uuid

import pytest
from rest_framework.exceptions import ValidationError
from rest_framework.test import APIRequestFactory

from apps.core.models import SystemConfiguration, TenantQuerySet
from common.exceptions import QuotaExceededError, custom_exception_handler
from common.middleware import RequestIDMiddleware


def test_tenant_queryset_rejects_none_organization():
    qs = TenantQuerySet(model=SystemConfiguration)
    with pytest.raises(ValueError, match="organization_id"):
        qs.for_organization(None)  # type: ignore[arg-type]


def test_tenant_queryset_filters_by_organization_id(monkeypatch):
    org_id = uuid.uuid4()
    qs = TenantQuerySet(model=SystemConfiguration)
    captured: dict[str, object] = {}

    def fake_filter(**kwargs):
        captured.update(kwargs)
        return "filtered-qs"

    monkeypatch.setattr(qs, "filter", fake_filter)
    result = qs.for_organization(org_id)

    assert result == "filtered-qs"
    assert captured == {"organization_id": org_id}


def test_custom_exception_handler_wraps_errors():
    factory = APIRequestFactory()
    request = factory.get("/api/v1/test/")
    RequestIDMiddleware(lambda r: None).process_request(request)

    exc = QuotaExceededError()
    response = custom_exception_handler(exc, {"request": request})

    assert response is not None
    assert response.status_code == 429
    assert response.data["error"]["code"] == "QUOTA_EXCEEDED"
    assert response.data["error"]["request_id"] == request.request_id


def test_custom_exception_handler_wraps_validation_error():
    factory = APIRequestFactory()
    request = factory.get("/api/v1/test/")
    RequestIDMiddleware(lambda r: None).process_request(request)

    exc = ValidationError({"email": ["This field is required."]})
    response = custom_exception_handler(exc, {"request": request})

    assert response is not None
    assert response.status_code == 400
    assert response.data["error"]["code"] == "INVALID"
    assert "email" in response.data["error"]["details"]
