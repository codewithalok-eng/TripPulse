from decimal import Decimal

from django.conf import settings
from django.db import models
from django.db.models import Q

from apps.core.models import BaseModel, TenantScopedModel


class PlanCode(models.TextChoices):
    STARTER = "STARTER", "Starter"
    PROFESSIONAL = "PROFESSIONAL", "Professional"
    ENTERPRISE = "ENTERPRISE", "Enterprise"


class SubscriptionStatus(models.TextChoices):
    TRIAL = "TRIAL", "Trial"
    ACTIVE = "ACTIVE", "Active"
    EXPIRED = "EXPIRED", "Expired"
    CANCELLED = "CANCELLED", "Cancelled"


class UsageMetricType(models.TextChoices):
    SEARCH_JOB = "SEARCH_JOB", "Search Job"
    SEARCH_QUERY = "SEARCH_QUERY", "Search Query"
    AI_EXTRACTION = "AI_EXTRACTION", "AI Extraction"


DEFAULT_SUBSCRIPTION_PLANS: dict[str, dict[str, object]] = {
    PlanCode.STARTER: {
        "name": "Starter",
        "max_hotels": 1,
        "monthly_search_limit": 50,
        "monthly_ai_extraction_limit": 200,
        "max_team_members": 3,
        "monthly_price_inr": Decimal("2999.00"),
        "feature_flags": {"excel_export": True, "ai_itinerary": False, "crm": False},
    },
    PlanCode.PROFESSIONAL: {
        "name": "Professional",
        "max_hotels": 5,
        "monthly_search_limit": 300,
        "monthly_ai_extraction_limit": 1500,
        "max_team_members": 15,
        "monthly_price_inr": Decimal("7999.00"),
        "feature_flags": {"excel_export": True, "ai_itinerary": True, "crm": True},
    },
    PlanCode.ENTERPRISE: {
        "name": "Enterprise",
        "max_hotels": 50,
        "monthly_search_limit": 2000,
        "monthly_ai_extraction_limit": 10000,
        "max_team_members": 100,
        "monthly_price_inr": Decimal("19999.00"),
        "feature_flags": {"excel_export": True, "ai_itinerary": True, "crm": True, "priority_support": True},
    },
}


class SubscriptionPlan(BaseModel):
    """Database-driven SaaS subscription plan limits (never hardcoded in logic)."""

    code = models.CharField(max_length=32, unique=True, choices=PlanCode.choices)
    name = models.CharField(max_length=100)
    max_hotels = models.PositiveIntegerField()
    monthly_search_limit = models.PositiveIntegerField()
    monthly_ai_extraction_limit = models.PositiveIntegerField()
    max_team_members = models.PositiveIntegerField()
    monthly_price_inr = models.DecimalField(max_digits=10, decimal_places=2)
    feature_flags = models.JSONField(default=dict)
    is_active = models.BooleanField(default=True)

    class Meta:
        db_table = "subscriptions_plan"
        ordering = ["monthly_price_inr"]

    def __str__(self) -> str:
        return f"{self.name} ({self.code})"


class Subscription(TenantScopedModel):
    """Active or trial subscription binding an organization to a plan."""

    plan = models.ForeignKey(
        SubscriptionPlan,
        on_delete=models.PROTECT,
        related_name="subscriptions",
    )
    status = models.CharField(
        max_length=20,
        choices=SubscriptionStatus.choices,
        default=SubscriptionStatus.TRIAL,
        db_index=True,
    )
    trial_ends_at = models.DateTimeField(null=True, blank=True)
    current_period_start = models.DateTimeField()
    current_period_end = models.DateTimeField()

    class Meta:
        db_table = "subscriptions_subscription"
        indexes = [
            models.Index(fields=["organization", "status"]),
        ]

    def __str__(self) -> str:
        return f"{self.organization.name} - {self.plan.code} ({self.status})"


class UsageRecord(TenantScopedModel):
    """Metered usage ledger for search jobs, queries, and AI extractions."""

    subscription = models.ForeignKey(
        Subscription,
        on_delete=models.CASCADE,
        related_name="usage_records",
    )
    metric_type = models.CharField(
        max_length=32,
        choices=UsageMetricType.choices,
        db_index=True,
    )
    quantity = models.PositiveIntegerField(default=1)
    billing_period_start = models.DateField(db_index=True)
    recorded_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "subscriptions_usage_record"
        indexes = [
            models.Index(fields=["organization", "metric_type", "billing_period_start"]),
        ]


class BillingTransactionType(models.TextChoices):
    ACTIVATION = "ACTIVATION", "Activation"
    UPGRADE = "UPGRADE", "Upgrade"
    DOWNGRADE = "DOWNGRADE", "Downgrade"
    RENEWAL = "RENEWAL", "Renewal"


class BillingTransactionStatus(models.TextChoices):
    CREATED = "CREATED", "Created"
    PAID = "PAID", "Paid"
    FAILED = "FAILED", "Failed"
    REFUNDED = "REFUNDED", "Refunded"


class BillingTransaction(TenantScopedModel):
    """Auditable payment ledger for subscription checkouts and renewals."""

    subscription = models.ForeignKey(
        Subscription,
        on_delete=models.CASCADE,
        related_name="transactions",
    )
    target_plan = models.ForeignKey(
        SubscriptionPlan,
        on_delete=models.PROTECT,
        related_name="billing_transactions",
    )
    initiated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="billing_transactions",
    )
    gateway_provider = models.CharField(max_length=32, default="mock")
    gateway_order_id = models.CharField(max_length=128, unique=True)
    gateway_payment_id = models.CharField(max_length=128, blank=True, db_index=True)
    idempotency_key = models.CharField(max_length=128, blank=True, db_index=True)
    amount = models.DecimalField(max_digits=10, decimal_places=2)
    currency = models.CharField(max_length=10, default="INR")
    transaction_type = models.CharField(
        max_length=20,
        choices=BillingTransactionType.choices,
        default=BillingTransactionType.ACTIVATION,
    )
    status = models.CharField(
        max_length=20,
        choices=BillingTransactionStatus.choices,
        default=BillingTransactionStatus.CREATED,
        db_index=True,
    )
    metadata = models.JSONField(default=dict)
    paid_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "subscriptions_billing_transaction"
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["organization", "idempotency_key"],
                condition=~Q(idempotency_key=""),
                name="uq_billing_txn_org_idempotency",
            ),
        ]
        indexes = [
            models.Index(fields=["organization", "status", "-created_at"]),
        ]

    def __str__(self) -> str:
        return f"BillingTxn({self.gateway_order_id} [{self.status}])"
