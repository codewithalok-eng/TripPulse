from django.urls import path

from .views import (
    BillingTransactionListView,
    CurrentSubscriptionView,
    RazorpayWebhookView,
    SubscriptionCancelView,
    SubscriptionCheckoutView,
    SubscriptionConfirmPaymentView,
    SubscriptionPlanListView,
)

app_name = "subscriptions"

urlpatterns = [
    path("plans/", SubscriptionPlanListView.as_view(), name="plan-list"),
    path("current/", CurrentSubscriptionView.as_view(), name="current-subscription"),
    path("transactions/", BillingTransactionListView.as_view(), name="transaction-list"),
    path("checkout/", SubscriptionCheckoutView.as_view(), name="checkout"),
    path("confirm/", SubscriptionConfirmPaymentView.as_view(), name="confirm-payment"),
    path("cancel/", SubscriptionCancelView.as_view(), name="cancel-subscription"),
    path("webhooks/razorpay/", RazorpayWebhookView.as_view(), name="razorpay-webhook"),
]
