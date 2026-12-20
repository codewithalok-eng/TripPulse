from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.organizations.permissions import HasOrganizationPermission, IsOrganizationMember
from apps.subscriptions.selectors import (
    get_current_subscription_details,
    list_active_plans,
    list_billing_transactions,
)
from apps.subscriptions.serializers import (
    BillingTransactionSerializer,
    CheckoutRequestSerializer,
    ConfirmPaymentRequestSerializer,
    CurrentSubscriptionResponseSerializer,
    SubscriptionPlanSerializer,
    SubscriptionSerializer,
)
from apps.subscriptions.services import (
    cancel_subscription,
    confirm_checkout_payment,
    create_checkout_order,
    ensure_default_plans,
    handle_payment_webhook,
)


class SubscriptionPlanListView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []

    @extend_schema(responses={200: SubscriptionPlanSerializer(many=True)})
    def get(self, request: Request) -> Response:
        ensure_default_plans()
        plans = list_active_plans()
        return Response(SubscriptionPlanSerializer(plans, many=True).data, status=status.HTTP_200_OK)


class CurrentSubscriptionView(APIView):
    permission_classes = [IsAuthenticated, IsOrganizationMember]

    @extend_schema(responses={200: CurrentSubscriptionResponseSerializer})
    def get(self, request: Request) -> Response:
        details = get_current_subscription_details(organization=request.organization)  # type: ignore[attr-defined]
        return Response(
            {
                "subscription": SubscriptionSerializer(details["subscription"]).data,
                "usage": details["usage"],
            },
            status=status.HTTP_200_OK,
        )


class BillingTransactionListView(APIView):
    permission_classes = [IsAuthenticated, HasOrganizationPermission]
    required_org_permission = "org.manage"

    @extend_schema(responses={200: BillingTransactionSerializer(many=True)})
    def get(self, request: Request) -> Response:
        txns = list_billing_transactions(organization=request.organization)  # type: ignore[attr-defined]
        return Response(
            BillingTransactionSerializer(txns, many=True).data,
            status=status.HTTP_200_OK,
        )


class SubscriptionCheckoutView(APIView):
    permission_classes = [IsAuthenticated, HasOrganizationPermission]
    required_org_permission = "billing.manage"

    @extend_schema(request=CheckoutRequestSerializer, responses={201: BillingTransactionSerializer})
    def post(self, request: Request) -> Response:
        serializer = CheckoutRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        idem_key = request.headers.get("Idempotency-Key", "")
        txn = create_checkout_order(
            organization=request.organization,  # type: ignore[attr-defined]
            actor=request.user,  # type: ignore[arg-type]
            plan_code=serializer.validated_data["plan_code"],
            idempotency_key=idem_key,
        )
        return Response(BillingTransactionSerializer(txn).data, status=status.HTTP_201_CREATED)


class SubscriptionConfirmPaymentView(APIView):
    permission_classes = [IsAuthenticated, HasOrganizationPermission]
    required_org_permission = "billing.manage"

    @extend_schema(
        request=ConfirmPaymentRequestSerializer,
        responses={200: BillingTransactionSerializer},
    )
    def post(self, request: Request) -> Response:
        serializer = ConfirmPaymentRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        txn = confirm_checkout_payment(
            organization=request.organization,  # type: ignore[attr-defined]
            **serializer.validated_data,
        )
        return Response(BillingTransactionSerializer(txn).data, status=status.HTTP_200_OK)


class SubscriptionCancelView(APIView):
    permission_classes = [IsAuthenticated, HasOrganizationPermission]
    required_org_permission = "billing.manage"

    @extend_schema(responses={200: SubscriptionSerializer})
    def post(self, request: Request) -> Response:
        sub = cancel_subscription(organization=request.organization)  # type: ignore[attr-defined]
        return Response(SubscriptionSerializer(sub).data, status=status.HTTP_200_OK)


class RazorpayWebhookView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []

    def post(self, request: Request) -> Response:
        signature = request.headers.get("X-Razorpay-Signature", "")
        result = handle_payment_webhook(
            raw_body=request.body,
            signature=signature,
        )
        return Response(result, status=status.HTTP_200_OK)
