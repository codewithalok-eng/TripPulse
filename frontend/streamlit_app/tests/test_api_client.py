import httpx
import pytest
import respx

from streamlit_app.api_client import APIError, BackendAPIClient


@respx.mock
def test_api_client_login_headers_and_token_refresh():
    client = BackendAPIClient(base_url="http://api.test/api/v1")

    respx.post("http://api.test/api/v1/auth/login/").mock(
        return_value=httpx.Response(
            200,
            json={
                "access": "acc-1",
                "refresh": "ref-1",
                "user": {"id": "u1", "email": "owner@nexus.test"},
            },
        )
    )
    login_data = client.login(email="owner@nexus.test", password="Password!2026")
    assert login_data["access"] == "acc-1"
    client.organization_id = "org-123"

    # First call gets 401 -> refreshes token -> retries and succeeds with X-Organization-ID header
    leads_route = respx.get("http://api.test/api/v1/leads/").mock(
        side_effect=[
            httpx.Response(401, json={"error": {"code": "UNAUTHORIZED", "message": "Expired"}}),
            httpx.Response(200, json={"count": 1, "results": [{"id": "lead-1", "total_score": 97}]}),
        ]
    )
    respx.post("http://api.test/api/v1/auth/token/refresh/").mock(
        return_value=httpx.Response(200, json={"access": "acc-2", "refresh": "ref-2"})
    )

    resp = client.list_leads(min_score=60)
    assert resp["count"] == 1
    assert client.access_token == "acc-2"
    assert client.refresh_token == "ref-2"
    assert leads_route.calls[1].request.headers["Authorization"] == "Bearer acc-2"
    assert leads_route.calls[1].request.headers["X-Organization-ID"] == "org-123"


@respx.mock
def test_api_client_raises_structured_api_error_and_downloads_excel_bytes():
    client = BackendAPIClient(
        base_url="http://api.test/api/v1",
        access_token="acc-1",
        organization_id="org-123",
    )

    respx.post("http://api.test/api/v1/search-jobs/").mock(
        return_value=httpx.Response(
            429,
            json={
                "error": {
                    "code": "QUOTA_EXCEEDED",
                    "message": "Monthly search limit exceeded.",
                }
            },
        )
    )
    with pytest.raises(APIError) as exc_info:
        client.create_search_job(hotel_id="hotel-1", max_queries=5)
    assert exc_info.value.status_code == 429
    assert exc_info.value.code == "QUOTA_EXCEEDED"

    respx.get("http://api.test/api/v1/reports/export/exp-1/download/").mock(
        return_value=httpx.Response(200, content=b"PK\x03\x04fake-xlsx-bytes")
    )
    data = client.download_excel_export("exp-1")
    assert data.startswith(b"PK\x03\x04")
