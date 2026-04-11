import random, string
from django.contrib.auth.models import AbstractBaseUser, BaseUserManager, PermissionsMixin
from django.db import models
from django.utils import timezone
from django.conf import settings


class UserManager(BaseUserManager):
    def create_user(self, phone, **extra_fields):
        if not phone:
            raise ValueError('Phone number is required')
        user = self.model(phone=phone, **extra_fields)
        user.set_unusable_password()
        user.save(using=self._db)
        return user

    def create_superuser(self, phone, password=None, **extra_fields):
        extra_fields.setdefault('is_staff', True)
        extra_fields.setdefault('is_superuser', True)
        user = self.model(phone=phone, **extra_fields)
        user.set_password(password)
        user.save(using=self._db)
        return user


class User(AbstractBaseUser, PermissionsMixin):
    ROLE_CUSTOMER = 'customer'
    ROLE_VENDOR   = 'vendor'
    ROLE_STAFF    = 'staff'
    ROLE_ADMIN    = 'admin'
    ROLE_CHOICES  = [
        (ROLE_CUSTOMER, 'Customer'),
        (ROLE_VENDOR,   'Vendor'),
        (ROLE_STAFF,    'Staff'),
        (ROLE_ADMIN,    'Admin'),
    ]

    phone       = models.CharField(max_length=15, unique=True)
    email       = models.EmailField(blank=True)
    full_name   = models.CharField(max_length=100, blank=True)
    role        = models.CharField(max_length=20, choices=ROLE_CHOICES, default=ROLE_CUSTOMER)
    is_active   = models.BooleanField(default=True)
    is_staff    = models.BooleanField(default=False)
    date_joined = models.DateTimeField(default=timezone.now)
    avatar      = models.ImageField(upload_to='avatars/', null=True, blank=True)

    # FCM push token for notifications
    fcm_token   = models.CharField(max_length=500, blank=True)

    USERNAME_FIELD  = 'phone'
    REQUIRED_FIELDS = []
    objects = UserManager()

    class Meta:
        db_table = 'users'

    def __str__(self):
        return f"{self.phone} ({self.role})"

    @property
    def is_vendor(self):
        return self.role == self.ROLE_VENDOR

    @property
    def is_customer(self):
        return self.role == self.ROLE_CUSTOMER


class OTP(models.Model):
    phone      = models.CharField(max_length=15)
    code       = models.CharField(max_length=10)
    created_at = models.DateTimeField(auto_now_add=True)
    is_used    = models.BooleanField(default=False)
    expires_at = models.DateTimeField()

    class Meta:
        db_table = 'otps'
        indexes  = [models.Index(fields=['phone', 'is_used'])]

    def __str__(self):
        return f"OTP:{self.code} for {self.phone}"

    @property
    def is_expired(self):
        return timezone.now() > self.expires_at

    @classmethod
    def generate(cls, phone):
        # Invalidate old OTPs
        cls.objects.filter(phone=phone, is_used=False).update(is_used=True)
        code = ''.join(random.choices(string.digits, k=settings.OTP_LENGTH))
        expires = timezone.now() + timezone.timedelta(minutes=settings.OTP_EXPIRY_MINUTES)
        return cls.objects.create(phone=phone, code=code, expires_at=expires)


class Address(models.Model):
    user         = models.ForeignKey(User, on_delete=models.CASCADE, related_name='addresses')
    label        = models.CharField(max_length=50, default='Home')
    full_address = models.TextField()
    city         = models.CharField(max_length=100)
    state        = models.CharField(max_length=100)
    pincode      = models.CharField(max_length=10)
    lat          = models.DecimalField(max_digits=10, decimal_places=7, null=True, blank=True)
    lng          = models.DecimalField(max_digits=10, decimal_places=7, null=True, blank=True)
    is_default   = models.BooleanField(default=False)

    class Meta:
        db_table = 'addresses'

    def save(self, *args, **kwargs):
        if self.is_default:
            Address.objects.filter(user=self.user, is_default=True).update(is_default=False)
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.label} — {self.user.phone}"
