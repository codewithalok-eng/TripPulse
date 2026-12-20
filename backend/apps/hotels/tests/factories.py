import factory

from apps.hotels.models import HotelCategory, HotelProfile
from apps.organizations.tests.factories import OrganizationFactory


class HotelProfileFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = HotelProfile

    organization = factory.SubFactory(OrganizationFactory)
    name = factory.Sequence(lambda n: f"Hotel Nexus {n}")
    category = HotelCategory.BUSINESS
    address_line = "Near Charbagh Railway Station"
    city = "Lucknow"
    state = "Uttar Pradesh"
    country = "India"
    pin_code = "226004"
    total_rooms = 45
    max_group_capacity = 40
    is_active = True
