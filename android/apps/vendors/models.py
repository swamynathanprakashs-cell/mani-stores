from django.db import models
from django.conf import settings


class Store(models.Model):
    """A vendor's store/shop"""
    STATUS_PENDING  = 'pending'
    STATUS_APPROVED = 'approved'
    STATUS_REJECTED = 'rejected'
    STATUS_SUSPENDED = 'suspended'
    STATUS_CHOICES = [
        (STATUS_PENDING,   'Pending Review'),
        (STATUS_APPROVED,  'Approved'),
        (STATUS_REJECTED,  'Rejected'),
        (STATUS_SUSPENDED, 'Suspended'),
    ]

    owner           = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='store')
    name            = models.CharField(max_length=200)
    slug            = models.SlugField(unique=True)
    description     = models.TextField(blank=True)
    logo            = models.ImageField(upload_to='store_logos/', null=True, blank=True)
    banner          = models.ImageField(upload_to='store_banners/', null=True, blank=True)
    category        = models.CharField(max_length=100)
    status          = models.CharField(max_length=20, choices=STATUS_CHOICES, default=STATUS_PENDING)
    commission_rate = models.DecimalField(max_digits=5, decimal_places=2, default=8.50)
    address         = models.TextField(blank=True)
    city            = models.CharField(max_length=100, blank=True)
    pincode         = models.CharField(max_length=10, blank=True)
    gstin           = models.CharField(max_length=20, blank=True)
    phone           = models.CharField(max_length=15, blank=True)
    email           = models.EmailField(blank=True)
    rating          = models.DecimalField(max_digits=3, decimal_places=2, default=0.0)
    total_orders    = models.PositiveIntegerField(default=0)
    is_active       = models.BooleanField(default=True)
    created_at      = models.DateTimeField(auto_now_add=True)
    updated_at      = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'stores'

    def __str__(self):
        return f"{self.name} ({self.status})"


class VendorDocument(models.Model):
    """KYC documents uploaded by vendor"""
    TYPE_AADHAR  = 'aadhar'
    TYPE_PAN     = 'pan'
    TYPE_GST     = 'gst'
    TYPE_BANK    = 'bank_statement'
    TYPE_CHOICES = [
        (TYPE_AADHAR, 'Aadhar Card'),
        (TYPE_PAN,    'PAN Card'),
        (TYPE_GST,    'GST Certificate'),
        (TYPE_BANK,   'Bank Statement'),
    ]

    store       = models.ForeignKey(Store, on_delete=models.CASCADE, related_name='documents')
    doc_type    = models.CharField(max_length=30, choices=TYPE_CHOICES)
    file        = models.FileField(upload_to='kyc_docs/')
    is_verified = models.BooleanField(default=False)
    uploaded_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'vendor_documents'


class VendorBankAccount(models.Model):
    """Bank account for payouts"""
    store          = models.OneToOneField(Store, on_delete=models.CASCADE, related_name='bank_account')
    account_name   = models.CharField(max_length=200)
    account_number = models.CharField(max_length=30)
    ifsc_code      = models.CharField(max_length=15)
    bank_name      = models.CharField(max_length=100)
    # Razorpay fund account ID for automated payouts
    razorpay_fund_account_id = models.CharField(max_length=100, blank=True)
    is_verified    = models.BooleanField(default=False)
    created_at     = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'vendor_bank_accounts'

    def __str__(self):
        return f"{self.store.name} — {self.bank_name}"
