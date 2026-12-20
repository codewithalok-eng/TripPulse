import json
from datetime import date
from decimal import Decimal

from django.core.management.base import BaseCommand

from apps.accounts.models import User
from apps.advertisements.models import Advertisement
from apps.hotels.models import HotelCategory, KeywordCategory
from apps.hotels.services import (
    add_hotel_keyword,
    add_room_category,
    create_hotel,
    upsert_search_configuration,
)
from apps.leads.models import LeadMatch
from apps.organizations.models import Organization
from apps.organizations.services import create_organization
from apps.search.models import SearchResult
from apps.search.services import create_and_dispatch_search_job, execute_search_job


class Command(BaseCommand):
    help = "Run an end-to-end Hotel Nexus, Lucknow demo pipeline using test/mock providers."

    def handle(self, *args, **options) -> None:
        owner, created = User.objects.get_or_create(
            email="demo.owner@nexushospitality.in",
            defaults={
                "full_name": "Vikram Mehta",
                "is_email_verified": True,
                "is_active": True,
            },
        )
        if created:
            owner.set_password("DemoNexus!2026")
            owner.save(update_fields=["password"])

        org = Organization.objects.filter(slug="nexus-hospitality").first()
        if org is None:
            org, _ = create_organization(
                creator=owner,
                name="Nexus Hospitality",
                slug="nexus-hospitality",
            )

        hotel = org.hotelprofile_set.filter(name="Hotel Nexus", city="Lucknow").first()
        if hotel is None:
            hotel = create_hotel(
                organization=org,
                name="Hotel Nexus",
                category=HotelCategory.BUSINESS,
                address_line="Station Road, Near Charbagh Railway Station",
                city="Lucknow",
                state="Uttar Pradesh",
                country="India",
                pin_code="226004",
                nearby_landmark="Near Charbagh Railway Station",
                business_phone="+915224001234",
                contact_email="bookings@nexushospitality.in",
                total_rooms=45,
                max_group_capacity=40,
                auto_geocode=True,
            )
            add_room_category(
                organization=org,
                hotel_id=hotel.id,
                name="Deluxe Twin",
                room_count=30,
                max_occupancy_per_room=3,
                base_tariff_inr=Decimal("3800.00"),
            )
            upsert_search_configuration(
                organization=org,
                hotel_id=hotel.id,
                target_start_date=date(2026, 12, 20),
                target_end_date=date(2026, 12, 30),
                min_group_size=5,
                max_group_size=40,
                nearby_cities=["Ayodhya", "Varanasi", "Kanpur"],
                travel_categories=["group tour", "pilgrimage"],
            )
            for kw in [
                "Lucknow tour",
                "Ayodhya tour",
                "Varanasi tour",
                "Nepal tour",
                "North India tour",
                "Charbagh",
                "Uttar Pradesh group tour",
            ]:
                add_hotel_keyword(
                    organization=org,
                    hotel_id=hotel.id,
                    keyword=kw,
                    category=KeywordCategory.CUSTOM,
                )

        job = create_and_dispatch_search_job(
            organization=org,
            hotel_id=hotel.id,
            triggered_by=owner,
            max_queries=5,
            dispatch_async=False,
        )
        job = execute_search_job(job_id=job.id, dispatch_collection=True)

        # Explicitly inspect persisted LeadMatches scored automatically for Hotel Nexus
        results = SearchResult.objects.filter(search_job=job).select_related("advertisement")
        ad_ids = [r.advertisement_id for r in results if r.advertisement_id is not None]
        ads = Advertisement.objects.filter(id__in=ad_ids).prefetch_related(
            "versions", "ad_contacts__contact__methods"
        )

        lead_matches = (
            LeadMatch.objects.filter(hotel=hotel, advertisement_id__in=ad_ids)
            .select_related("advertisement", "trip_package")
            .prefetch_related("score_reasons", "advertisement__ad_contacts__contact__methods")
            .order_by("-total_score")
        )

        leads_output = []
        for lead in lead_matches:
            pkg = lead.trip_package
            ad = lead.advertisement
            contacts = [
                {
                    "company_name": ac.contact.company_name,
                    "contact_person": ac.contact.contact_person,
                    "methods": [
                        f"{m.method_type}: {m.normalized_value}"
                        for m in ac.contact.methods.all()
                    ],
                }
                for ac in ad.ad_contacts.all()
            ]
            leads_output.append(
                {
                    "lead_id": str(lead.id),
                    "total_score": lead.total_score,
                    "priority_tier": lead.priority_tier,
                    "source_url": ad.canonical_url,
                    "package_name": pkg.package_name,
                    "route": pkg.advertised_route,
                    "group_size": pkg.group_size,
                    "target_city_stop_type": lead.target_city_stop_type,
                    "date_match_status": lead.date_match_status,
                    "estimated_arrival_date": (
                        str(lead.estimated_arrival_date) if lead.estimated_arrival_date else None
                    ),
                    "overnight_classification": lead.overnight_classification,
                    "score_breakdown": [
                        f"{r.component_key}: {r.points_awarded}/{r.max_points} ({r.explanation})"
                        for r in lead.score_reasons.all()
                    ],
                    "contacts": contacts,
                }
            )

        summary = {
            "organization": org.name,
            "hotel": f"{hotel.name} ({hotel.city}, {hotel.state})",
            "coordinates": [str(hotel.latitude), str(hotel.longitude)],
            "search_job_id": str(job.id),
            "search_status": job.status,
            "queries_generated": list(job.queries.values_list("query_text", flat=True)),
            "unique_ads_collected": ads.count(),
            "qualified_leads": leads_output,
        }
        self.stdout.write(json.dumps(summary, indent=2))
