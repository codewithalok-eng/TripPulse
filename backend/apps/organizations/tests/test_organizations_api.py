import re

import pytest
from django.core import mail
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APIRequestFactory

from apps.accounts.tests.factories import UserFactory
from apps.organizations.models import OrganizationMembership, RoleCode
from apps.organizations.permissions import resolve_tenant_from_request
from apps.organizations.services import create_organization


def _extract_invite_token(body: str) -> str:
    match = re.search(r"Token:\s*(\S+)", body)
    assert match is not None
    return match.group(1)


@pytest.mark.django_db
def test_create_organization_assigns_owner_role(api_client):
    owner = UserFactory(email="owner@nexus.test")
    api_client.force_authenticate(user=owner)

    resp = api_client.post(
        reverse("organizations:organization-list-create"),
        {"name": "Nexus Hospitality", "country": "India"},
        format="json",
    )
    assert resp.status_code == status.HTTP_201_CREATED
    assert resp.data["name"] == "Nexus Hospitality"
    assert resp.data["slug"] == "nexus-hospitality"

    my_orgs = api_client.get(reverse("organizations:my-organizations"))
    assert my_orgs.status_code == status.HTTP_200_OK
    assert len(my_orgs.data) == 1
    assert my_orgs.data[0]["role"]["code"] == RoleCode.ORG_OWNER


@pytest.mark.django_db
def test_cross_tenant_isolation_blocks_other_organization_access(api_client):
    owner_a = UserFactory(email="owner_a@nexus.test")
    owner_b = UserFactory(email="owner_b@otherhotel.test")
    org_a, _ = create_organization(creator=owner_a, name="Nexus Hospitality")
    create_organization(creator=owner_b, name="Other Hospitality")

    api_client.force_authenticate(user=owner_b)
    detail = api_client.get(
        reverse("organizations:organization-detail", kwargs={"organization_id": org_a.id})
    )
    assert detail.status_code == status.HTTP_403_FORBIDDEN

    members = api_client.get(
        reverse("organizations:organization-members", kwargs={"organization_id": org_a.id})
    )
    assert members.status_code == status.HTTP_403_FORBIDDEN


@pytest.mark.django_db
def test_invitation_onboarding_and_rbac_permissions(
    api_client, django_capture_on_commit_callbacks
):
    owner = UserFactory(email="owner@nexus.test")
    sales_user = UserFactory(email="sales@nexus.test")
    intruder = UserFactory(email="intruder@other.test")
    org, _ = create_organization(creator=owner, name="Nexus Hospitality")

    # Owner invites sales executive
    api_client.force_authenticate(user=owner)
    with django_capture_on_commit_callbacks(execute=True):
        invite_resp = api_client.post(
            reverse("organizations:organization-invitations", kwargs={"organization_id": org.id}),
            {"email": sales_user.email, "role_code": RoleCode.HOTEL_SALES_EXEC},
            format="json",
        )
    assert invite_resp.status_code == status.HTTP_201_CREATED
    assert len(mail.outbox) == 1
    token = _extract_invite_token(mail.outbox[0].body)

    # Intruder with different email cannot accept token
    api_client.force_authenticate(user=intruder)
    hijack_resp = api_client.post(
        reverse("organizations:accept-invitation"),
        {"token": token},
        format="json",
    )
    assert hijack_resp.status_code == status.HTTP_403_FORBIDDEN

    # Invited user accepts invitation
    api_client.force_authenticate(user=sales_user)
    accept_resp = api_client.post(
        reverse("organizations:accept-invitation"),
        {"token": token},
        format="json",
    )
    assert accept_resp.status_code == status.HTTP_200_OK
    assert accept_resp.data["role_code"] == RoleCode.HOTEL_SALES_EXEC

    # Sales executive can view org members, but cannot invite or update org
    members_resp = api_client.get(
        reverse("organizations:organization-members", kwargs={"organization_id": org.id})
    )
    assert members_resp.status_code == status.HTTP_200_OK
    assert len(members_resp.data) == 2

    forbidden_invite = api_client.post(
        reverse("organizations:organization-invitations", kwargs={"organization_id": org.id}),
        {"email": "someone@nexus.test", "role_code": RoleCode.HOTEL_MANAGER},
        format="json",
    )
    assert forbidden_invite.status_code == status.HTTP_403_FORBIDDEN

    forbidden_patch = api_client.patch(
        reverse("organizations:organization-detail", kwargs={"organization_id": org.id}),
        {"name": "Renamed By Sales"},
        format="json",
    )
    assert forbidden_patch.status_code == status.HTTP_403_FORBIDDEN


@pytest.mark.django_db
def test_cannot_demote_or_deactivate_last_organization_owner(api_client):
    owner = UserFactory(email="sole_owner@nexus.test")
    org, owner_membership = create_organization(creator=owner, name="Nexus Hospitality")

    api_client.force_authenticate(user=owner)
    demote_resp = api_client.patch(
        reverse(
            "organizations:organization-member-detail",
            kwargs={"organization_id": org.id, "member_id": owner_membership.id},
        ),
        {"role_code": RoleCode.ORG_ADMIN},
        format="json",
    )
    assert demote_resp.status_code == status.HTTP_400_BAD_REQUEST

    deactivate_resp = api_client.patch(
        reverse(
            "organizations:organization-member-detail",
            kwargs={"organization_id": org.id, "member_id": owner_membership.id},
        ),
        {"is_active": False},
        format="json",
    )
    assert deactivate_resp.status_code == status.HTTP_400_BAD_REQUEST
    assert OrganizationMembership.objects.filter(id=owner_membership.id, is_active=True).exists()


@pytest.mark.django_db
def test_header_tenant_resolution_requires_header_for_multi_org_users():
    user = UserFactory(email="multi@nexus.test")
    org1, _ = create_organization(creator=user, name="Nexus North")
    factory = APIRequestFactory()

    # Single org resolves automatically without header
    req_single = factory.get("/api/v1/hotels/")
    req_single.user = user
    resolved_org, _ = resolve_tenant_from_request(req_single)  # type: ignore[arg-type]
    assert resolved_org.id == org1.id

    # Two orgs require X-Organization-ID header
    org2, _ = create_organization(creator=user, name="Nexus South")
    req_multi_missing = factory.get("/api/v1/hotels/")
    req_multi_missing.user = user
    with pytest.raises(Exception) as exc_info:
        resolve_tenant_from_request(req_multi_missing)  # type: ignore[arg-type]
    assert "X-Organization-ID" in str(exc_info.value)

    req_multi_valid = factory.get("/api/v1/hotels/", HTTP_X_ORGANIZATION_ID=str(org2.id))
    req_multi_valid.user = user
    resolved_org2, _ = resolve_tenant_from_request(req_multi_valid)  # type: ignore[arg-type]
    assert resolved_org2.id == org2.id
