from django.db import models
from django.conf import settings
from apps.products.models import Product
from apps.vendors.models import Store


class Cart(models.Model):
    user       = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='cart')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'carts'

    @property
    def total(self):
        return sum(item.subtotal for item in self.items.all())

    @property
    def item_count(self):
        return self.items.count()


class CartItem(models.Model):
    cart     = models.ForeignKey(Cart, on_delete=models.CASCADE, related_name='items')
    product  = models.ForeignKey(Product, on_delete=models.CASCADE)
    quantity = models.PositiveIntegerField(default=1)

    class Meta:
        db_table = 'cart_items'
        unique_together = [['cart', 'product']]

    @property
    def subtotal(self):
        return self.product.price * self.quantity

    def clean(self):
        from django.core.exceptions import ValidationError
        if self.quantity > self.product.stock:
            raise ValidationError(f"Only {self.product.stock} units available.")


class Order(models.Model):
    STATUS_PENDING    = 'pending'
    STATUS_CONFIRMED  = 'confirmed'
    STATUS_PACKED     = 'packed'
    STATUS_DISPATCHED = 'dispatched'
    STATUS_DELIVERED  = 'delivered'
    STATUS_CANCELLED  = 'cancelled'
    STATUS_REFUNDED   = 'refunded'
    STATUS_CHOICES    = [
        (STATUS_PENDING,    'Payment Pending'),
        (STATUS_CONFIRMED,  'Confirmed'),
        (STATUS_PACKED,     'Packed'),
        (STATUS_DISPATCHED, 'Out for Delivery'),
        (STATUS_DELIVERED,  'Delivered'),
        (STATUS_CANCELLED,  'Cancelled'),
        (STATUS_REFUNDED,   'Refunded'),
    ]

    PAYMENT_RAZORPAY = 'razorpay'
    PAYMENT_COD      = 'cod'
    PAYMENT_CHOICES  = [
        (PAYMENT_RAZORPAY, 'Razorpay'),
        (PAYMENT_COD,      'Cash on Delivery'),
    ]

    PAY_STATUS_PENDING  = 'pending'
    PAY_STATUS_PAID     = 'paid'
    PAY_STATUS_FAILED   = 'failed'
    PAY_STATUS_REFUNDED = 'refunded'
    PAY_STATUS_CHOICES  = [
        (PAY_STATUS_PENDING,  'Pending'),
        (PAY_STATUS_PAID,     'Paid'),
        (PAY_STATUS_FAILED,   'Failed'),
        (PAY_STATUS_REFUNDED, 'Refunded'),
    ]

    user             = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='orders')
    order_number     = models.CharField(max_length=20, unique=True)
    status           = models.CharField(max_length=20, choices=STATUS_CHOICES, default=STATUS_PENDING)
    payment_method   = models.CharField(max_length=20, choices=PAYMENT_CHOICES)
    payment_status   = models.CharField(max_length=20, choices=PAY_STATUS_CHOICES, default=PAY_STATUS_PENDING)

    # Address snapshot (store at order time — not FK so address changes don't affect old orders)
    delivery_address = models.TextField()
    delivery_city    = models.CharField(max_length=100)
    delivery_pincode = models.CharField(max_length=10)

    subtotal         = models.DecimalField(max_digits=10, decimal_places=2)
    delivery_charge  = models.DecimalField(max_digits=8,  decimal_places=2, default=0)
    total_amount     = models.DecimalField(max_digits=10, decimal_places=2)

    notes            = models.TextField(blank=True)
    created_at       = models.DateTimeField(auto_now_add=True)
    updated_at       = models.DateTimeField(auto_now=True)
    delivered_at     = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = 'orders'
        ordering = ['-created_at']
        indexes  = [models.Index(fields=['user', 'status'])]

    def __str__(self):
        return f"Order {self.order_number} — {self.user.phone}"

    @classmethod
    def generate_order_number(cls):
        import random, string
        while True:
            num = 'ORD-' + ''.join(random.choices(string.digits, k=8))
            if not cls.objects.filter(order_number=num).exists():
                return num


class OrderItem(models.Model):
    order      = models.ForeignKey(Order, on_delete=models.CASCADE, related_name='items')
    product    = models.ForeignKey(Product, on_delete=models.PROTECT)
    store      = models.ForeignKey(Store, on_delete=models.PROTECT)
    quantity   = models.PositiveIntegerField()
    unit_price = models.DecimalField(max_digits=10, decimal_places=2)
    subtotal   = models.DecimalField(max_digits=10, decimal_places=2)

    # Vendor item status (vendor can update independently)
    STATUS_PENDING    = 'pending'
    STATUS_CONFIRMED  = 'confirmed'
    STATUS_PACKED     = 'packed'
    STATUS_DISPATCHED = 'dispatched'
    STATUS_DELIVERED  = 'delivered'
    STATUS_CHOICES    = [
        (STATUS_PENDING,    'Pending'),
        (STATUS_CONFIRMED,  'Confirmed'),
        (STATUS_PACKED,     'Packed'),
        (STATUS_DISPATCHED, 'Dispatched'),
        (STATUS_DELIVERED,  'Delivered'),
    ]
    vendor_status = models.CharField(max_length=20, choices=STATUS_CHOICES, default=STATUS_PENDING)

    class Meta:
        db_table = 'order_items'

    def save(self, *args, **kwargs):
        self.subtotal = self.unit_price * self.quantity
        super().save(*args, **kwargs)


class OrderStatusHistory(models.Model):
    """Tracks every status change for audit trail"""
    order      = models.ForeignKey(Order, on_delete=models.CASCADE, related_name='history')
    old_status = models.CharField(max_length=20)
    new_status = models.CharField(max_length=20)
    changed_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True)
    note       = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'order_status_history'
        ordering = ['-created_at']
