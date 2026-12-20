from datetime import date
from decimal import Decimal

from django.conf import settings
from django.core.management.base import BaseCommand
from django.db import transaction

from apps.accounts.models import User
from apps.hotels.models import (
    HotelKeyword,
    HotelProfile,
    HotelRoomCategory,
    HotelSearchConfiguration,
    KeywordCategory,
)
from apps.organizations.models import Organization, OrganizationMembership, RoleCode
from apps.organizations.services import create_organization, ensure_default_roles
from apps.search.models import SearchJob
from apps.search.services import create_and_dispatch_search_job, execute_search_job


class Command(BaseCommand):
    help = "Seed an idempotent local Hotel Nexus (Lucknow) demo workspace for development/UI tours."

    def handle(self, *args, **options) -> None:
        if not settings.DEBUG:
            self.stderr.write(self.style.ERROR("seed_demo_data can only run when DEBUG=True."))
            return

        roles = ensure_default_roles()

        super_admin, created_sa = User.objects.get_or_create(
            email="super@hotelnexus.demo",
            defaults={
                "full_name": "Platform Super Admin",
                "is_super_admin": True,
                "is_staff": True,
                "is_superuser": True,
                "is_email_verified": True,
                "is_active": True,
            },
        )
        if created_sa:
            super_admin.set_password("DemoPass!2026")
            super_admin.save()

        owner, created_owner = User.objects.get_or_create(
            email="owner@hotelnexus.demo",
            defaults={
                "full_name": "Aarav Verma (Hotel Nexus Owner)",
                "is_email_verified": True,
                "is_active": True,
            },
        )
        if created_owner:
            owner.set_password("DemoPass!2026")
            owner.save()

        sales, created_sales = User.objects.get_or_create(
            email="sales@hotelnexus.demo",
            defaults={
                "full_name": "Neha Sharma (Sales Executive)",
                "is_email_verified": True,
                "is_active": True,
            },
        )
        if created_sales:
            sales.set_password("DemoPass!2026")
            sales.save()

        org = Organization.objects.filter(name="Nexus Hospitality").first()
        if org is None:
            org, _ = create_organization(creator=owner, name="Nexus Hospitality")

        OrganizationMembership.objects.get_or_create(
            organization=org,
            user=sales,
            defaults={"role": roles[RoleCode.HOTEL_SALES_EXEC], "is_active": True},
        )

        hotel, _ = HotelProfile.objects.get_or_create(
            organization=org,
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
                "nearby_landmark": "Charbagh",
                "total_rooms": 45,
                "max_group_capacity": 65,
                "description": "Group-friendly hotel ideal for Ayodhya, Varanasi, and North India tour coaches.",
                "is_active": True,
            },
        )

        HotelRoomCategory.objects.get_or_create(
            organization=org,
            hotel=hotel,
            name="Deluxe Twin Group Room",
            defaults={
                "room_count": 30,
                "base_tariff_inr": Decimal("2800.00"),
                "max_occupancy_per_room": 2,
            },
        )

        HotelSearchConfiguration.objects.get_or_create(
            organization=org,
            hotel=hotel,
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
                organization=org,
                hotel=hotel,
                keyword=kw,
                defaults={"category": KeywordCategory.CITY, "is_active": True},
            )

        if not SearchJob.objects.filter(hotel=hotel).exists():
            with transaction.atomic():
                job = create_and_dispatch_search_job(
                    organization=org,
                    hotel_id=hotel.id,
                    triggered_by=owner,
                    source_codes=["mock_search", "mock_social"],
                    max_queries=4,
                    dispatch_async=False,
                )
            execute_search_job(job_id=job.id, dispatch_collection=True)

        self.stdout.write(
            self.style.SUCCESS(
                "Demo seed ready! Sign in at http://localhost:8501 with "
                "owner@hotelnexus.demo / DemoPass!2026 (Super Admin: super@hotelnexus.demo / DemoPass!2026)"
            )
        )
