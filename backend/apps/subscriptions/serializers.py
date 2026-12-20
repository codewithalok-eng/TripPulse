from rest_framework import serializers

from apps.subscriptions.models import (
    BillingTransaction,
    PlanCode,
    Subscription,
    SubscriptionPlan,
)


class SubscriptionPlanSerializer(serializers.ModelSerializer):
    class Meta:
        model = SubscriptionPlan
        fields = (
            "id",
            "code",
            "name",
            "max_hotels",
            "monthly_search_limit",
            "monthly_ai_extraction_limit",
            "max_team_members",
            "monthly_price_inr",
            "feature_flags",
            "is_active",
        )
        read_only_fields = fields


class SubscriptionSerializer(serializers.ModelSerializer):
    plan = SubscriptionPlanSerializer(read_only=True)

    class Meta:
        model = Subscription
        fields = (
            "id",
            "organization",
            "plan",
            "status",
            "trial_ends_at",
            "current_period_start",
            "current_period_end",
        )
        read_only_fields = fields


class CurrentSubscriptionResponseSerializer(serializers.Serializer):
    subscription = SubscriptionSerializer()
    usage = serializers.DictField()


class BillingTransactionSerializer(serializers.ModelSerializer):
    target_plan_code = serializers.CharField(source="target_plan.code", read_only=True)
    target_plan_name = serializers.CharField(source="target_plan.name", read_only=True)

    class Meta:
        model = BillingTransaction
        fields = (
            "id",
            "gateway_provider",
            "gateway_order_id",
            "gateway_payment_id",
            "target_plan_code",
            "target_plan_name",
            "amount",
            "currency",
            "transaction_type",
            "status",
            "paid_at",
            "created_at",
        )
        read_only_fields = fields


class CheckoutRequestSerializer(serializers.Serializer):
    plan_code = serializers.ChoiceField(choices=PlanCode.choices)


class ConfirmPaymentRequestSerializer(serializers.Serializer):
    gateway_order_id = serializers.CharField(max_length=128)
    gateway_payment_id = serializers.CharField(max_length=128)
    gateway_signature = serializers.CharField(max_length=256)
