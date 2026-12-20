from django.db import migrations

DEFAULT_SOURCES = [
    {
        "code": "mock_search",
        "name": "Mock Search Provider (Dev/Test)",
        "source_type": "SEARCH_API",
        "provider_key": "mock",
        "base_url": "https://mock.local",
        "is_active": True,
        "respects_robots_txt": True,
        "rate_limit_config": {"requests_per_minute": 600},
        "terms_notes": "Deterministic offline search fixture provider.",
    },
    {
        "code": "serper_web",
        "name": "Serper Google Search API",
        "source_type": "SEARCH_API",
        "provider_key": "serper",
        "base_url": "https://google.serper.dev",
        "is_active": False,
        "respects_robots_txt": True,
        "rate_limit_config": {"requests_per_minute": 60},
        "terms_notes": "Requires SERPER_API_KEY.",
    },
    {
        "code": "google_cse",
        "name": "Google Custom Search JSON API",
        "source_type": "SEARCH_API",
        "provider_key": "google_cse",
        "base_url": "https://www.googleapis.com/customsearch/v1",
        "is_active": False,
        "respects_robots_txt": True,
        "rate_limit_config": {"requests_per_minute": 60},
        "terms_notes": "Requires GOOGLE_CSE_API_KEY and GOOGLE_CSE_CX.",
    },
]


def seed_sources(apps, schema_editor):
    Source = apps.get_model("sources", "Source")
    for item in DEFAULT_SOURCES:
        Source.objects.get_or_create(code=item["code"], defaults=item)


def unseed_sources(apps, schema_editor):
    Source = apps.get_model("sources", "Source")
    Source.objects.filter(code__in=[s["code"] for s in DEFAULT_SOURCES]).delete()


class Migration(migrations.Migration):
    dependencies = [
        ("sources", "0001_initial"),
    ]

    operations = [
        migrations.RunPython(seed_sources, reverse_code=unseed_sources),
    ]
