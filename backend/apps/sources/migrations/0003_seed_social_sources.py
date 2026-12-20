from django.db import migrations

SOCIAL_SOURCES = [
    {
        "code": "mock_social",
        "name": "Mock Social Media & Video Discovery (YouTube/FB/IG Demo)",
        "source_type": "SOCIAL_API",
        "provider_key": "mock_social",
        "base_url": "https://www.youtube.com",
        "is_active": True,
        "respects_robots_txt": True,
        "rate_limit_config": {"requests_per_minute": 300},
        "terms_notes": "Deterministic offline social & video tour announcement fixtures.",
    },
    {
        "code": "youtube_social",
        "name": "YouTube Data API v3",
        "source_type": "SOCIAL_API",
        "provider_key": "youtube",
        "base_url": "https://www.googleapis.com/youtube/v3",
        "is_active": False,
        "respects_robots_txt": True,
        "rate_limit_config": {"requests_per_minute": 60},
        "terms_notes": "Requires YOUTUBE_API_KEY and Google YouTube Data API v3 quota.",
    },
]


def seed_social_sources(apps, schema_editor):
    Source = apps.get_model("sources", "Source")
    for item in SOCIAL_SOURCES:
        Source.objects.get_or_create(code=item["code"], defaults=item)


def unseed_social_sources(apps, schema_editor):
    Source = apps.get_model("sources", "Source")
    Source.objects.filter(code__in=[s["code"] for s in SOCIAL_SOURCES]).delete()


class Migration(migrations.Migration):
    dependencies = [
        ("sources", "0002_seed_default_sources"),
    ]

    operations = [
        migrations.RunPython(seed_social_sources, reverse_code=unseed_social_sources),
    ]
