from django.db import migrations

from apps.organizations.models import ROLE_PERMISSION_CATALOG


def seed_default_roles(apps, schema_editor):
    Role = apps.get_model("organizations", "Role")
    for code, meta in ROLE_PERMISSION_CATALOG.items():
        Role.objects.get_or_create(
            code=code,
            defaults={
                "name": str(meta["name"]),
                "description": str(meta["description"]),
                "permissions": list(meta["permissions"]),
                "is_system_role": True,
            },
        )


def unseed_default_roles(apps, schema_editor):
    Role = apps.get_model("organizations", "Role")
    Role.objects.filter(code__in=list(ROLE_PERMISSION_CATALOG.keys()), is_system_role=True).delete()


class Migration(migrations.Migration):
    dependencies = [
        ("organizations", "0001_initial"),
    ]

    operations = [
        migrations.RunPython(seed_default_roles, reverse_code=unseed_default_roles),
    ]
