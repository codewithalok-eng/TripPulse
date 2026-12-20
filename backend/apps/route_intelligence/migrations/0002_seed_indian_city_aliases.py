from decimal import Decimal

from django.db import migrations

SEED_CITIES = [
    ("Lucknow", "Uttar Pradesh", "India", Decimal("26.846700"), Decimal("80.946200"), ["Lucknow", "Lakhnau", "Luckhnow", "लखनऊ"]),
    ("Ayodhya", "Uttar Pradesh", "India", Decimal("26.792200"), Decimal("82.199800"), ["Ayodhya", "Faizabad", "अयोध्या"]),
    ("Varanasi", "Uttar Pradesh", "India", Decimal("25.317600"), Decimal("82.973900"), ["Varanasi", "Banaras", "Benares", "Kashi", "Varanashi", "वाराणसी", "काशी"]),
    ("Prayagraj", "Uttar Pradesh", "India", Decimal("25.435800"), Decimal("81.846300"), ["Prayagraj", "Allahabad", "प्रयागराज"]),
    ("Kanpur", "Uttar Pradesh", "India", Decimal("26.449900"), Decimal("80.331900"), ["Kanpur", "Cawnpore", "कानपुर"]),
    ("Agra", "Uttar Pradesh", "India", Decimal("27.176700"), Decimal("78.008100"), ["Agra", "आगरा"]),
    ("Gorakhpur", "Uttar Pradesh", "India", Decimal("26.760600"), Decimal("83.373200"), ["Gorakhpur", "गोरखपुर"]),
    ("Mathura", "Uttar Pradesh", "India", Decimal("27.492400"), Decimal("77.673700"), ["Mathura", "मथुरा"]),
    ("Delhi", "Delhi", "India", Decimal("28.613900"), Decimal("77.209000"), ["Delhi", "New Delhi", "दिल्ली", "नई दिल्ली"]),
    ("Jaipur", "Rajasthan", "India", Decimal("26.912400"), Decimal("75.787300"), ["Jaipur", "जयपुर"]),
    ("Haridwar", "Uttarakhand", "India", Decimal("29.945700"), Decimal("78.164200"), ["Haridwar", "हरिद्वार"]),
    ("Kathmandu", "Bagmati", "Nepal", Decimal("27.717200"), Decimal("85.324000"), ["Kathmandu", "काठमांडू"]),
]


def seed_city_aliases(apps, schema_editor):
    CityAlias = apps.get_model("route_intelligence", "CityAlias")
    for canonical, state, country, lat, lng, aliases in SEED_CITIES:
        for alias in aliases:
            CityAlias.objects.get_or_create(
                alias_name=alias,
                state=state,
                country=country,
                defaults={
                    "canonical_city": canonical,
                    "latitude": lat,
                    "longitude": lng,
                },
            )


def unseed_city_aliases(apps, schema_editor):
    CityAlias = apps.get_model("route_intelligence", "CityAlias")
    all_aliases = [a for _, _, _, _, _, aliases in SEED_CITIES for a in aliases]
    CityAlias.objects.filter(alias_name__in=all_aliases).delete()


class Migration(migrations.Migration):
    dependencies = [
        ("route_intelligence", "0001_initial"),
    ]

    operations = [
        migrations.RunPython(seed_city_aliases, reverse_code=unseed_city_aliases),
    ]
