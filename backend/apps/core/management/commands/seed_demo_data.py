from datetime import date
from decimal import Decimal

from django.conf import settings
from django.core.management.base import BaseCommand
from django.db import transaction

from apps.accounts.models import User
from apps.crm.services import assign_lead, log_lead_activity
from apps.hotels.models import (
    HotelKeyword,
    HotelProfile,
    HotelRoomCategory,
    HotelSearchConfiguration,
    KeywordCategory,
)
from apps.leads.models import LeadMatch
from apps.organizations.models import Organization, OrganizationMembership, RoleCode
from apps.organizations.services import create_organization, ensure_default_roles
from apps.search.models import SearchJob
from apps.search.services import create_and_dispatch_search_job, execute_search_job


def _get_or_create_demo_user(
    *,
    email: str,
    full_name: str,
    password: str = "DemoPass!2026",
    is_super_admin: bool = False,
) -> User:
    user, created = User.objects.get_or_create(
        email=email,
        defaults={
            "full_name": full_name,
            "is_super_admin": is_super_admin,
            "is_staff": is_super_admin,
            "is_superuser": is_super_admin,
            "is_email_verified": True,
            "is_active": True,
        },
    )
    if created:
        user.set_password(password)
        user.save()
    return user


class Command(BaseCommand):
    help = (
        "Seed idempotent TripPulse multi-tenant dummy data with Hotel Nexus "
        "as one of the subscribed tenant hotels (not Super Admin)."
    )

    def handle(self, *args, **options) -> None:
        if not settings.DEBUG:
            self.stderr.write(self.style.ERROR("seed_demo_data can only run when DEBUG=True."))
            return

        roles = ensure_default_roles()

        # 1. Separate Platform Super Admin (not attached to any hotel)
        _get_or_create_demo_user(
            email="admin@trippulse.demo",
            full_name="TripPulse Platform Admin",
            is_super_admin=True,
        )

        # 2. Tenant Organization 1: Nexus Hospitality (owns Hotel Nexus + Hotel Nexus Kashi)
        nexus_owner = _get_or_create_demo_user(
            email="owner@nexushospitality.demo",
            full_name="Aarav Verma (Nexus Hospitality Owner)",
        )
        nexus_sales = _get_or_create_demo_user(
            email="sales@nexushospitality.demo",
            full_name="Neha Sharma (Hotel Nexus Sales)",
        )
        nexus_org = Organization.objects.filter(name="Nexus Hospitality").first()
        if nexus_org is None:
            nexus_org, _ = create_organization(creator=nexus_owner, name="Nexus Hospitality")

        OrganizationMembership.objects.get_or_create(
            organization=nexus_org,
            user=nexus_sales,
            defaults={"role": roles[RoleCode.HOTEL_SALES_EXEC], "is_active": True},
        )

        hotel_nexus_lko, _ = HotelProfile.objects.get_or_create(
            organization=nexus_org,
            name="Hotel Nexus",
            city="Lucknow",
            defaults={
                "category": "3-Star Business & Group Hotel",
                "address_line": "Station Road, Near Charbagh Railway Station",
                "state": "Uttar Pradesh",
                "country": "India",
                "pin_code": "226004",
                "latitude": Decimal("26.831700"),
                "longitude": Decimal("80.922100"),
                "website": "https://hotelnexus.example.in",
                "business_phone": "+91-522-4001122",
                "contact_email": "groups@hotelnexus.example.in",
                "nearby_landmark": "Charbagh",
                "total_rooms": 45,
                "max_group_capacity": 65,
                "description": (
                    "Group-friendly hotel near Charbagh ideal for Ayodhya, Varanasi, "
                    "and North India tour batches."
                ),
                "is_active": True,
            },
        )
        HotelRoomCategory.objects.get_or_create(
            organization=nexus_org,
            hotel=hotel_nexus_lko,
            name="Deluxe Twin Group Room",
            defaults={
                "room_count": 30,
                "base_tariff_inr": Decimal("2800.00"),
                "max_occupancy_per_room": 2,
            },
        )
        HotelSearchConfiguration.objects.get_or_create(
            organization=nexus_org,
            hotel=hotel_nexus_lko,
            defaults={
                "target_start_date": date(2026, 12, 20),
                "target_end_date": date(2026, 12, 30),
                "min_group_size": 5,
                "max_group_size": 40,
                "nearby_cities": ["Ayodhya", "Varanasi"],
                "travel_categories": ["group tour", "pilgrimage"],
                "preferred_sources": ["mock_search", "mock_social"],
                "is_auto_search_enabled": True,
            },
        )
        for kw in (
            "Lucknow tour",
            "Ayodhya tour",
            "Varanasi tour",
            "North India group tour",
            "Charbagh",
        ):
            HotelKeyword.objects.get_or_create(
                organization=nexus_org,
                hotel=hotel_nexus_lko,
                keyword=kw,
                defaults={"category": KeywordCategory.CITY, "is_active": True},
            )

        hotel_nexus_vns, _ = HotelProfile.objects.get_or_create(
            organization=nexus_org,
            name="Hotel Nexus Kashi",
            city="Varanasi",
            defaults={
                "category": "3-Star Boutique Hotel",
                "address_line": "Cantt Station Road, Varanasi",
                "state": "Uttar Pradesh",
                "country": "India",
                "pin_code": "221002",
                "latitude": Decimal("25.327200"),
                "longitude": Decimal("82.987000"),
                "website": "https://kashi.hotelnexus.example.in",
                "business_phone": "+91-542-4003344",
                "contact_email": "kashi@hotelnexus.example.in",
                "nearby_landmark": "Varanasi Cantt",
                "total_rooms": 38,
                "max_group_capacity": 55,
                "description": "Group accommodation near Varanasi Cantt for Ganga Aarti tours.",
                "is_active": True,
            },
        )
        HotelSearchConfiguration.objects.get_or_create(
            organization=nexus_org,
            hotel=hotel_nexus_vns,
            defaults={
                "target_start_date": date(2026, 12, 20),
                "target_end_date": date(2026, 12, 30),
                "min_group_size": 5,
                "max_group_size": 40,
                "nearby_cities": ["Ayodhya", "Lucknow"],
                "travel_categories": ["pilgrimage", "group tour"],
                "preferred_sources": ["mock_search"],
                "is_auto_search_enabled": True,
            },
        )
        HotelKeyword.objects.get_or_create(
            organization=nexus_org,
            hotel=hotel_nexus_vns,
            keyword="Varanasi tour",
            defaults={"category": KeywordCategory.CITY, "is_active": True},
        )

        # 3. Tenant Organization 2: Awadh Heritage Stays (independent tenant isolation demo)
        awadh_owner = _get_or_create_demo_user(
            email="owner@awadhstays.demo",
            full_name="Priya Tiwari (Awadh Stays Owner)",
        )
        awadh_org = Organization.objects.filter(name="Awadh Heritage Stays").first()
        if awadh_org is None:
            awadh_org, _ = create_organization(creator=awadh_owner, name="Awadh Heritage Stays")

        hotel_awadh, _ = HotelProfile.objects.get_or_create(
            organization=awadh_org,
            name="Awadh Palace Inn",
            city="Ayodhya",
            defaults={
                "category": "Heritage Group Stay",
                "address_line": "Ram Path, Ayodhya",
                "state": "Uttar Pradesh",
                "country": "India",
                "pin_code": "224123",
                "latitude": Decimal("26.792200"),
                "longitude": Decimal("82.199800"),
                "nearby_landmark": "Ram Mandir Corridor",
                "total_rooms": 32,
                "max_group_capacity": 50,
                "description": "Pilgrimage group stay in Ayodhya.",
                "is_active": True,
            },
        )
        HotelSearchConfiguration.objects.get_or_create(
            organization=awadh_org,
            hotel=hotel_awadh,
            defaults={
                "target_start_date": date(2026, 12, 20),
                "target_end_date": date(2026, 12, 30),
                "min_group_size": 5,
                "max_group_size": 45,
                "nearby_cities": ["Lucknow", "Varanasi"],
                "travel_categories": ["pilgrimage"],
                "preferred_sources": ["mock_search", "mock_social"],
                "is_auto_search_enabled": True,
            },
        )

        # Run initial Web + Social discovery across hotels if no SearchJobs exist yet
        for org, hotel, user, sources in (
            (nexus_org, hotel_nexus_lko, nexus_owner, ["mock_search", "mock_social"]),
            (nexus_org, hotel_nexus_vns, nexus_owner, ["mock_search"]),
            (awadh_org, hotel_awadh, awadh_owner, ["mock_search", "mock_social"]),
        ):
            if not SearchJob.objects.filter(hotel=hotel).exists():
                with transaction.atomic():
                    job = create_and_dispatch_search_job(
                        organization=org,
                        hotel_id=hotel.id,
                        triggered_by=user,
                        source_codes=sources,
                        max_queries=3,
                        dispatch_async=False,
                    )
                execute_search_job(job_id=job.id, dispatch_collection=True)

        # Seed a sample CRM assignment + outreach log on Hotel Nexus's top lead
        top_lead = (
            LeadMatch.objects.filter(organization=nexus_org, hotel=hotel_nexus_lko)
            .order_by("-total_score")
            .first()
        )
        if top_lead is not None and not top_lead.assignments.exists():
            assign_lead(
                organization=nexus_org,
                lead_id=top_lead.id,
                assignee_user_id=nexus_sales.id,
                assigned_by=nexus_owner,
            )
            log_lead_activity(
                organization=nexus_org,
                lead_id=top_lead.id,
                actor=nexus_sales,
                activity_type="CONTACT_ATTEMPT",
                contact_channel="WHATSAPP",
                notes="Shared group tariff sheet for 24 Dec Charbagh check-in.",
            )

        self.stdout.write(
            self.style.SUCCESS(
                "TripPulse dummy data ready!\n"
                "- Nexus Hospitality (Hotel Nexus Lucknow & Varanasi): owner@nexushospitality.demo / DemoPass!2026\n"
                "- Hotel Nexus Sales Exec: sales@nexushospitality.demo / DemoPass!2026\n"
                "- Awadh Heritage Stays (Awadh Palace Inn): owner@awadhstays.demo / DemoPass!2026\n"
                "- TripPulse Platform Super Admin: admin@trippulse.demo / DemoPass!2026"
            )
        )
