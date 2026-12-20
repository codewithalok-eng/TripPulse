from django.db import migrations

from apps.subscriptions.models import DEFAULT_SUBSCRIPTION_PLANS


def seed_plans(apps, schema_editor):
    SubscriptionPlan = apps.get_model("subscriptions", "SubscriptionPlan")
    for code, meta in DEFAULT_SUBSCRIPTION_PLANS.items():
        SubscriptionPlan.objects.get_or_create(code=code, defaults=dict(meta))


def unseed_plans(apps, schema_editor):
    SubscriptionPlan = apps.get_model("subscriptions", "SubscriptionPlan")
    SubscriptionPlan.objects.filter(code__in=list(DEFAULT_SUBSCRIPTION_PLANS.keys())).delete()


class Migration(migrations.Migration):
    dependencies = [
        ("subscriptions", "0001_initial"),
    ]

    operations = [
        migrations.RunPython(seed_plans, reverse_code=unseed_plans),
    ]
