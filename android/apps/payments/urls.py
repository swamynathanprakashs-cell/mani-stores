from django.urls import path
from .views import (
    RazorpayCreateOrderView, RazorpayVerifyView,
    RazorpayWebhookView, VendorPayoutListView,
    VendorEarningsSummaryView,
)

urlpatterns = [
    path('razorpay/create/',  RazorpayCreateOrderView.as_view(), name='razorpay-create'),
    path('razorpay/verify/',  RazorpayVerifyView.as_view(),      name='razorpay-verify'),
    path('razorpay/webhook/', RazorpayWebhookView.as_view(),     name='razorpay-webhook'),
    path('payouts/',          VendorPayoutListView.as_view(),    name='payout-list'),
    path('earnings/',         VendorEarningsSummaryView.as_view(),name='earnings-summary'),
]
