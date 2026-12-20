from django.contrib import admin

from .models import BillingTransaction, Subscription, SubscriptionPlan, UsageRecord


@admin.register(SubscriptionPlan)
class SubscriptionPlanAdmin(admin.ModelAdmin):
    list_display = (
        "code",
        "name",
        "max_hotels",
        "monthly_search_limit",
        "monthly_ai_extraction_limit",
        "max_team_members",
        "monthly_price_inr",
        "is_active",
    )
    readonly_fields = ("id", "created_at", "updated_at")


@admin.register(Subscription)
class SubscriptionAdmin(admin.ModelAdmin):
    list_display = ("organization", "plan", "status", "current_period_start", "current_period_end")
    list_filter = ("status", "plan")
    readonly_fields = ("id", "created_at", "updated_at")


@admin.register(UsageRecord)
class UsageRecordAdmin(admin.ModelAdmin):
    list_display = ("organization", "metric_type", "quantity", "billing_period_start", "recorded_at")
    list_filter = ("metric_type",)
    readonly_fields = ("id", "created_at", "updated_at", "recorded_at")


@admin.register(BillingTransaction)
class BillingTransactionAdmin(admin.ModelAdmin):
    list_display = (
        "gateway_order_id",
        "organization",
        "target_plan",
        "transaction_type",
        "amount",
        "currency",
        "status",
        "paid_at",
    )
    list_filter = ("status", "transaction_type", "gateway_provider")
    search_fields = ("gateway_order_id", "gateway_payment_id", "organization__name")
    readonly_fields = ("id", "created_at", "updated_at", "paid_at")
