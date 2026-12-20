from django.contrib import admin

from .models import AdvertisementContact, Contact, ContactMethod


class ContactMethodInline(admin.TabularInline):
    model = ContactMethod
    extra = 0
    readonly_fields = ("id", "created_at", "updated_at")


@admin.register(Contact)
class ContactAdmin(admin.ModelAdmin):
    list_display = ("company_name", "contact_person", "city", "website", "created_at")
    search_fields = ("company_name", "contact_person", "city", "methods__normalized_value")
    readonly_fields = ("id", "dedup_key", "created_at", "updated_at")
    inlines = [ContactMethodInline]


@admin.register(AdvertisementContact)
class AdvertisementContactAdmin(admin.ModelAdmin):
    list_display = ("contact", "advertisement", "confidence", "created_at")
    readonly_fields = ("id", "created_at", "updated_at")
