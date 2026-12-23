import os
from typing import Any

import httpx


class APIError(Exception):
    """Structured error raised when the Django REST API returns a non-2xx response."""

    def __init__(
        self,
        status_code: int,
        message: str,
        code: str = "API_ERROR",
        details: Any = None,
    ) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.message = message
        self.code = code
        self.details = details


def _format_error_details(details: Any) -> str:
    """Convert DRF field error details into a concise human-readable string."""
    if isinstance(details, dict):
        parts: list[str] = []
        for field, value in details.items():
            if isinstance(value, list):
                joined = "; ".join(str(item) for item in value)
                parts.append(joined if field == "non_field_errors" else f"{field}: {joined}")
            elif isinstance(value, dict):
                nested = _format_error_details(value)
                parts.append(f"{field}: {nested}" if nested else str(field))
            else:
                parts.append(f"{field}: {value}")
        return " | ".join(parts)
    if isinstance(details, list):
        return "; ".join(str(item) for item in details)
    return str(details) if details else ""


class BackendAPIClient:
    """Thin HTTP client communicating strictly with the Django /api/v1/ REST API."""

    def __init__(
        self,
        base_url: str | None = None,
        access_token: str | None = None,
        refresh_token: str | None = None,
        organization_id: str | None = None,
        timeout: float = 15.0,
    ) -> None:
        self.base_url = (
            base_url or os.getenv("API_BASE_URL", "http://localhost:8000/api/v1")
        ).rstrip("/")
        self.access_token = access_token
        self.refresh_token = refresh_token
        self.organization_id = organization_id
        self.timeout = timeout

    def _headers(self, extra: dict[str, str] | None = None) -> dict[str, str]:
        headers: dict[str, str] = {"Accept": "application/json"}
        if self.access_token:
            headers["Authorization"] = f"Bearer {self.access_token}"
        if self.organization_id:
            headers["X-Organization-ID"] = str(self.organization_id)
        if extra:
            headers.update(extra)
        return headers

    def _raise_api_error(self, response: httpx.Response) -> None:
        try:
            payload = response.json()
        except ValueError:
            raise APIError(response.status_code, response.text or "Request failed.") from None

        if isinstance(payload, dict) and "error" in payload and isinstance(payload["error"], dict):
            err = payload["error"]
            base_msg = str(err.get("message") or payload)
            details = err.get("details")
            formatted_details = _format_error_details(details)
            # Surface field-level validation issues rather than hiding them behind a generic banner.
            if formatted_details and base_msg == "Request validation failed.":
                message = formatted_details
            elif formatted_details and formatted_details not in base_msg:
                message = f"{base_msg} ({formatted_details})"
            else:
                message = base_msg
            raise APIError(
                response.status_code,
                message,
                code=str(err.get("code") or "API_ERROR"),
                details=details,
            )
        raise APIError(response.status_code, str(payload))

    def _try_refresh_access_token(self) -> bool:
        if not self.refresh_token:
            return False
        try:
            resp = httpx.post(
                f"{self.base_url}/auth/token/refresh/",
                json={"refresh": self.refresh_token},
                timeout=self.timeout,
            )
        except httpx.HTTPError:
            return False
        if resp.status_code != 200:
            return False
        data = resp.json()
        self.access_token = data.get("access")
        if data.get("refresh"):
            self.refresh_token = data["refresh"]
        return bool(self.access_token)

    def _request(
        self,
        method: str,
        path: str,
        *,
        params: dict[str, Any] | None = None,
        json_body: dict[str, Any] | None = None,
        extra_headers: dict[str, str] | None = None,
        raw_bytes: bool = False,
    ) -> Any:
        url = f"{self.base_url}/{path.lstrip('/')}"
        clean_params = (
            {k: v for k, v in params.items() if v is not None and v != ""}
            if params
            else None
        )
        try:
            response = httpx.request(
                method,
                url,
                headers=self._headers(extra_headers),
                params=clean_params,
                json=json_body,
                timeout=self.timeout,
            )
            if response.status_code == 401 and self._try_refresh_access_token():
                response = httpx.request(
                    method,
                    url,
                    headers=self._headers(extra_headers),
                    params=clean_params,
                    json=json_body,
                    timeout=self.timeout,
                )
        except httpx.HTTPError as exc:
            raise APIError(
                503,
                f"Unable to reach TripPulse API at {self.base_url}: {exc}",
                code="API_UNREACHABLE",
            ) from exc

        if response.status_code >= 400:
            self._raise_api_error(response)

        if raw_bytes:
            return response.content
        if response.status_code == 204 or not response.content:
            return None
        return response.json()

    # ------------------------------------------
    # Health & Authentication
    # ------------------------------------------
    def get_health(self) -> dict[str, Any]:
        return self._request("GET", "/health/")

    def register(self, *, email: str, password: str, full_name: str = "") -> dict[str, Any]:
        return self._request(
            "POST",
            "/auth/register/",
            json_body={"email": email, "password": password, "full_name": full_name},
        )

    def verify_email(
        self,
        *,
        token: str = "",
        email: str = "",
        otp: str = "",
    ) -> dict[str, Any]:
        payload: dict[str, Any] = {}
        if token.strip():
            payload["token"] = token.strip()
        if email.strip():
            payload["email"] = email.strip()
        if otp.strip():
            payload["otp"] = otp.strip()
        return self._request("POST", "/auth/verify-email/", json_body=payload)

    def resend_verification(self, *, email: str) -> dict[str, Any]:
        return self._request("POST", "/auth/resend-verification/", json_body={"email": email})

    def login(self, *, email: str, password: str) -> dict[str, Any]:
        data = self._request(
            "POST",
            "/auth/login/",
            json_body={"email": email, "password": password},
        )
        self.access_token = data["access"]
        self.refresh_token = data["refresh"]
        return data

    def logout(self) -> None:
        if self.refresh_token:
            try:
                self._request("POST", "/auth/logout/", json_body={"refresh": self.refresh_token})
            finally:
                self.access_token = None
                self.refresh_token = None
                self.organization_id = None

    def get_me(self) -> dict[str, Any]:
        return self._request("GET", "/auth/me/")

    # ------------------------------------------
    # Organizations
    # ------------------------------------------
    def list_my_organizations(self) -> list[dict[str, Any]]:
        return self._request("GET", "/organizations/me/")

    def create_organization(self, *, name: str, country: str = "India") -> dict[str, Any]:
        org = self._request(
            "POST",
            "/organizations/",
            json_body={"name": name, "country": country},
        )
        self.organization_id = org["id"]
        return org

    def accept_invitation(self, *, token: str) -> dict[str, Any]:
        return self._request("POST", "/organizations/invitations/accept/", json_body={"token": token})

    def list_organization_members(self, organization_id: str) -> list[dict[str, Any]]:
        return self._request("GET", f"/organizations/{organization_id}/members/")

    def list_organization_invitations(self, organization_id: str) -> list[dict[str, Any]]:
        return self._request("GET", f"/organizations/{organization_id}/invitations/")

    def invite_organization_member(
        self, organization_id: str, *, email: str, role_code: str
    ) -> dict[str, Any]:
        return self._request(
            "POST",
            f"/organizations/{organization_id}/invitations/",
            json_body={"email": email, "role_code": role_code},
        )

    def update_organization_member(
        self,
        organization_id: str,
        member_id: str,
        **fields: Any,
    ) -> dict[str, Any]:
        payload = {k: v for k, v in fields.items() if v is not None}
        return self._request(
            "PATCH",
            f"/organizations/{organization_id}/members/{member_id}/",
            json_body=payload,
        )

    # ------------------------------------------
    # Hotels & Configuration
    # ------------------------------------------
    def geocode_address(self, *, address_query: str) -> dict[str, Any]:
        return self._request("POST", "/hotels/geocode/", json_body={"address_query": address_query})

    def list_hotels(self, **filters: Any) -> dict[str, Any]:
        return self._request("GET", "/hotels/", params=filters)

    def create_hotel(self, payload: dict[str, Any]) -> dict[str, Any]:
        return self._request("POST", "/hotels/", json_body=payload)

    def upsert_search_config(self, hotel_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        return self._request("PUT", f"/hotels/{hotel_id}/search-config/", json_body=payload)

    def add_hotel_keyword(self, hotel_id: str, *, keyword: str, category: str) -> dict[str, Any]:
        return self._request(
            "POST",
            f"/hotels/{hotel_id}/keywords/",
            json_body={"keyword": keyword, "category": category},
        )

    def delete_hotel_keyword(self, hotel_id: str, keyword_id: str) -> None:
        self._request("DELETE", f"/hotels/{hotel_id}/keywords/{keyword_id}/")

    def add_room_category(self, hotel_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        return self._request("POST", f"/hotels/{hotel_id}/room-categories/", json_body=payload)

    # ------------------------------------------
    # Search Jobs
    # ------------------------------------------
    def list_sources(self) -> list[dict[str, Any]]:
        return self._request("GET", "/sources/")

    def list_search_jobs(self, **filters: Any) -> dict[str, Any]:
        return self._request("GET", "/search-jobs/", params=filters)

    def create_search_job(
        self,
        *,
        hotel_id: str,
        max_queries: int = 10,
        source_codes: list[str] | None = None,
        idempotency_key: str | None = None,
    ) -> dict[str, Any]:
        extra = {"Idempotency-Key": idempotency_key} if idempotency_key else None
        payload: dict[str, Any] = {"hotel_id": hotel_id, "max_queries": max_queries}
        if source_codes:
            payload["source_codes"] = source_codes
        return self._request(
            "POST",
            "/search-jobs/",
            json_body=payload,
            extra_headers=extra,
        )

    def get_search_job(self, job_id: str) -> dict[str, Any]:
        return self._request("GET", f"/search-jobs/{job_id}/")

    def cancel_search_job(self, job_id: str) -> dict[str, Any]:
        return self._request("POST", f"/search-jobs/{job_id}/cancel/")

    # ------------------------------------------
    # Leads, Scoring & Reports
    # ------------------------------------------
    def list_leads(self, **filters: Any) -> dict[str, Any]:
        return self._request("GET", "/leads/", params=filters)

    def get_lead(self, lead_id: str) -> dict[str, Any]:
        return self._request("GET", f"/leads/{lead_id}/")

    def rescore_hotel_leads(self, hotel_id: str) -> dict[str, Any]:
        return self._request("POST", "/leads/rescore/", json_body={"hotel_id": hotel_id})

    def assign_lead(self, lead_id: str, *, assigned_to_user_id: str) -> dict[str, Any]:
        return self._request(
            "POST",
            f"/leads/{lead_id}/assign/",
            json_body={"assigned_to": assigned_to_user_id},
        )

    def update_lead_status(
        self,
        lead_id: str,
        *,
        crm_status: str,
        notes: str = "",
        booking_value: str | None = None,
    ) -> dict[str, Any]:
        payload: dict[str, Any] = {"crm_status": crm_status, "notes": notes}
        if booking_value is not None and booking_value != "":
            payload["booking_value"] = booking_value
        return self._request("PATCH", f"/leads/{lead_id}/status/", json_body=payload)

    def add_lead_activity(
        self,
        lead_id: str,
        *,
        activity_type: str,
        notes: str,
        contact_channel: str = "",
    ) -> dict[str, Any]:
        return self._request(
            "POST",
            f"/leads/{lead_id}/activities/",
            json_body={
                "activity_type": activity_type,
                "contact_channel": contact_channel,
                "notes": notes,
            },
        )

    def get_crm_performance(self, **params: Any) -> list[dict[str, Any]]:
        return self._request("GET", "/crm/performance/", params=params)

    # ------------------------------------------
    # Subscriptions & Billing
    # ------------------------------------------
    def list_subscription_plans(self) -> list[dict[str, Any]]:
        return self._request("GET", "/subscriptions/plans/")

    def get_current_subscription(self) -> dict[str, Any]:
        return self._request("GET", "/subscriptions/current/")

    def list_billing_transactions(self) -> list[dict[str, Any]]:
        return self._request("GET", "/subscriptions/transactions/")

    def create_checkout(self, *, plan_code: str, idempotency_key: str | None = None) -> dict[str, Any]:
        extra = {"Idempotency-Key": idempotency_key} if idempotency_key else None
        return self._request(
            "POST",
            "/subscriptions/checkout/",
            json_body={"plan_code": plan_code},
            extra_headers=extra,
        )

    def confirm_payment(
        self,
        *,
        gateway_order_id: str,
        gateway_payment_id: str,
        gateway_signature: str,
    ) -> dict[str, Any]:
        return self._request(
            "POST",
            "/subscriptions/confirm/",
            json_body={
                "gateway_order_id": gateway_order_id,
                "gateway_payment_id": gateway_payment_id,
                "gateway_signature": gateway_signature,
            },
        )

    # ------------------------------------------
    # Notifications & Super Admin
    # ------------------------------------------
    def list_notifications(self, unread_only: bool = False) -> list[dict[str, Any]]:
        params = {"unread_only": "true"} if unread_only else None
        return self._request("GET", "/notifications/", params=params)

    def mark_notification_read(self, notification_id: str) -> dict[str, Any]:
        return self._request("POST", f"/notifications/{notification_id}/read/")

    def get_super_admin_overview(self) -> dict[str, Any]:
        return self._request("GET", "/super-admin/overview/")

    def list_super_admin_organizations(self) -> list[dict[str, Any]]:
        return self._request("GET", "/super-admin/organizations/")

    def update_super_admin_org_status(self, organization_id: str, status_val: str) -> dict[str, Any]:
        return self._request(
            "PATCH",
            f"/super-admin/organizations/{organization_id}/status/",
            json_body={"status": status_val},
        )

    def get_super_admin_failed_jobs(self) -> dict[str, Any]:
        return self._request("GET", "/super-admin/failed-jobs/")

    def list_super_admin_hotels(self) -> list[dict[str, Any]]:
        return self._request("GET", "/super-admin/hotels/")

    def list_super_admin_plans(self) -> list[dict[str, Any]]:
        return self._request("GET", "/super-admin/plans/")

    def update_super_admin_plan(self, plan_id: str, **fields: Any) -> dict[str, Any]:
        payload = {k: v for k, v in fields.items() if v is not None}
        return self._request("PATCH", f"/super-admin/plans/{plan_id}/", json_body=payload)

    def list_super_admin_sources(self) -> list[dict[str, Any]]:
        return self._request("GET", "/super-admin/sources/")

    def update_super_admin_source(self, source_id: str, **fields: Any) -> dict[str, Any]:
        payload = {k: v for k, v in fields.items() if v is not None}
        return self._request("PATCH", f"/super-admin/sources/{source_id}/", json_body=payload)

    def list_audit_logs(self, **params: Any) -> dict[str, Any]:
        return self._request("GET", "/audit/", params=params)

    def get_reports_summary(self, **params: Any) -> dict[str, Any]:
        return self._request("GET", "/reports/summary/", params=params)

    def get_hotel_wise_report(self) -> list[dict[str, Any]]:
        return self._request("GET", "/reports/hotels/")

    def get_daily_report(self, **params: Any) -> list[dict[str, Any]]:
        return self._request("GET", "/reports/daily/", params=params)

    def create_excel_export(self, filters_payload: dict[str, Any]) -> dict[str, Any]:
        return self._request("POST", "/reports/export/", json_body=filters_payload)

    def get_export_job(self, export_id: str) -> dict[str, Any]:
        return self._request("GET", f"/reports/export/{export_id}/")

    def download_excel_export(self, export_id: str) -> bytes:
        return self._request("GET", f"/reports/export/{export_id}/download/", raw_bytes=True)
