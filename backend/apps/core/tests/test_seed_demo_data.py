import pytest
from django.core.management import call_command
from django.test import override_settings

from apps.accounts.models import User
from apps.hotels.models import HotelProfile
from apps.leads.models import LeadMatch
from apps.organizations.models import Organization


@pytest.mark.django_db
@override_settings(DEBUG=True)
def test_seed_demo_data_models_hotel_nexus_as_tenant_and_is_idempotent(
    django_capture_on_commit_callbacks,
):
    with django_capture_on_commit_callbacks(execute=True):
        call_command("seed_demo_data")
    with django_capture_on_commit_callbacks(execute=True):
        call_command("seed_demo_data")

    super_admin = User.objects.get(email="admin@trippulse.demo")
    nexus_owner = User.objects.get(email="owner@nexushospitality.demo")

    assert super_admin.is_super_admin is True
    assert nexus_owner.is_super_admin is False

    assert Organization.objects.filter(name="Nexus Hospitality").exists()
    assert Organization.objects.filter(name="Awadh Heritage Stays").exists()
    assert HotelProfile.objects.filter(name="Hotel Nexus", city="Lucknow").exists()
    assert HotelProfile.objects.filter(name="Hotel Nexus Kashi", city="Varanasi").exists()
    assert HotelProfile.objects.filter(name="Awadh Palace Inn", city="Ayodhya").exists()
    assert LeadMatch.objects.filter(hotel__name="Hotel Nexus").exists()
