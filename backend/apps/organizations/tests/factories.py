import factory

from apps.accounts.tests.factories import UserFactory
from apps.organizations.models import Organization, OrganizationStatus


class OrganizationFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = Organization

    name = factory.Sequence(lambda n: f"Hospitality Group {n}")
    slug = factory.Sequence(lambda n: f"hospitality-group-{n}")
    status = OrganizationStatus.ACTIVE
    country = "India"
    created_by = factory.SubFactory(UserFactory)
