import factory

from apps.accounts.models import User


class UserFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = User
        skip_postgeneration_save = True

    email = factory.Sequence(lambda n: f"user{n}@nexushospitality.test")
    full_name = factory.Sequence(lambda n: f"Nexus User {n}")
    is_active = True
    is_email_verified = True
    is_super_admin = False

    @factory.post_generation
    def password(self, create, extracted, **kwargs):
        raw_password = extracted or "StrongPass!2026"
        self.set_password(raw_password)
        if create:
            self.save(update_fields=["password"])
