from django.contrib import admin

from .models import HotelKeyword, HotelProfile, HotelRoomCategory, HotelSearchConfiguration


class HotelRoomCategoryInline(admin.TabularInline):
    model = HotelRoomCategory
    extra = 0
    readonly_fields = ("id", "organization", "created_at", "updated_at")


class HotelKeywordInline(admin.TabularInline):
    model = HotelKeyword
    extra = 0
    readonly_fields = ("id", "organization", "created_at", "updated_at")


@admin.register(HotelProfile)
class HotelProfileAdmin(admin.ModelAdmin):
    list_display = (
        "name",
        "organization",
        "city",
        "state",
        "total_rooms",
        "max_group_capacity",
        "location_verified",
        "is_active",
    )
    list_filter = ("is_active", "category", "state", "country", "location_verified")
    search_fields = ("name", "city", "state", "nearby_landmark", "organization__name")
    readonly_fields = ("id", "created_at", "updated_at")
    inlines = [HotelRoomCategoryInline, HotelKeywordInline]


@admin.register(HotelSearchConfiguration)
class HotelSearchConfigurationAdmin(admin.ModelAdmin):
    list_display = (
        "hotel",
        "organization",
        "target_start_date",
        "target_end_date",
        "min_group_size",
        "max_group_size",
        "is_auto_search_enabled",
    )
    list_filter = ("is_auto_search_enabled",)
    search_fields = ("hotel__name", "organization__name")
    readonly_fields = ("id", "created_at", "updated_at")
