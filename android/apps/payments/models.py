from django.db import models
from django.conf import settings
from apps.vendors.models import Store
from apps.orders.models import Order


class Payment(models.Model):
    """Tracks Razorpay payment attempts"""
    STATUS_CREATED  = 'created'
    STATUS_SUCCESS  = 'success'
    STATUS_FAILED   = 'failed'
    STATUS_REFUNDED = 'refunded'
    STATUS_CHOICES  = [
        (STATUS_CREATED,  'Created'),
        (STATUS_SUCCESS,  'Success'),
        (STATUS_FAILED,   'Failed'),
        (STATUS_REFUNDED, 'Refunded'),
    ]

    order               = models.OneToOneField(Order, on_delete=models.CASCADE, related_name='payment')
    razorpay_order_id   = models.CharField(max_length=100, blank=True)
    razorpay_payment_id = models.CharField(max_length=100, blank=True)
    razorpay_signature  = models.CharField(max_length=500, blank=True)
    amount              = models.DecimalField(max_digits=10, decimal_places=2)
    currency            = models.CharField(max_length=5, default='INR')
    status              = models.CharField(max_length=20, choices=STATUS_CHOICES, default=STATUS_CREATED)
    failure_reason      = models.TextField(blank=True)
    created_at          = models.DateTimeField(auto_now_add=True)
    updated_at          = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'payments'

    def __str__(self):
        return f"Payment {self.razorpay_payment_id or 'pending'} — {self.order.order_number}"


class VendorPayout(models.Model):
    """Commission split and payout per vendor per order"""
    STATUS_PENDING   = 'pending'
    STATUS_PROCESSED = 'processed'
    STATUS_FAILED    = 'failed'
    STATUS_CHOICES   = [
        (STATUS_PENDING,   'Pending'),
        (STATUS_PROCESSED, 'Processed'),
        (STATUS_FAILED,    'Failed'),
    ]

    store        = models.ForeignKey(Store, on_delete=models.PROTECT, related_name='payouts')
    order        = models.ForeignKey(Order, on_delete=models.PROTECT, related_name='payouts')
    gross_amount = models.DecimalField(max_digits=10, decimal_places=2)
    commission   = models.DecimalField(max_digits=10, decimal_places=2)
    net_amount   = models.DecimalField(max_digits=10, decimal_places=2)
    status       = models.CharField(max_length=20, choices=STATUS_CHOICES, default=STATUS_PENDING)
    razorpay_payout_id = models.CharField(max_length=100, blank=True)
    processed_at = models.DateTimeField(null=True, blank=True)
    created_at   = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'vendor_payouts'
        unique_together = [['store', 'order']]

    def __str__(self):
        return f"Payout {self.store.name} — {self.order.order_number} — Rs.{self.net_amount}"
