from django.db import models
from apps.vendors.models import Store


class Category(models.Model):
    name        = models.CharField(max_length=100)
    slug        = models.SlugField(unique=True)
    description = models.TextField(blank=True)
    image       = models.ImageField(upload_to='categories/', null=True, blank=True)
    parent      = models.ForeignKey('self', on_delete=models.SET_NULL, null=True, blank=True, related_name='children')
    is_active   = models.BooleanField(default=True)
    order       = models.PositiveIntegerField(default=0)

    class Meta:
        db_table  = 'categories'
        ordering  = ['order', 'name']
        verbose_name_plural = 'categories'

    def __str__(self):
        return self.name


class Product(models.Model):
    store       = models.ForeignKey(Store, on_delete=models.CASCADE, related_name='products')
    category    = models.ForeignKey(Category, on_delete=models.SET_NULL, null=True, related_name='products')
    name        = models.CharField(max_length=200)
    slug        = models.SlugField(max_length=250)
    description = models.TextField(blank=True)
    barcode     = models.CharField(max_length=50, blank=True, db_index=True)

    # Pricing
    price         = models.DecimalField(max_digits=10, decimal_places=2)
    mrp           = models.DecimalField(max_digits=10, decimal_places=2)
    discount_pct  = models.DecimalField(max_digits=5, decimal_places=2, default=0)

    # Inventory
    stock         = models.PositiveIntegerField(default=0)
    low_stock_threshold = models.PositiveIntegerField(default=10)
    unit          = models.CharField(max_length=30, default='piece')

    # Meta
    is_active     = models.BooleanField(default=True)
    is_featured   = models.BooleanField(default=False)
    rating        = models.DecimalField(max_digits=3, decimal_places=2, default=0.0)
    review_count  = models.PositiveIntegerField(default=0)
    created_at    = models.DateTimeField(auto_now_add=True)
    updated_at    = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'products'
        indexes  = [
            models.Index(fields=['store', 'is_active']),
            models.Index(fields=['category', 'is_active']),
            models.Index(fields=['barcode']),
        ]

    def __str__(self):
        return f"{self.name} — {self.store.name}"

    @property
    def is_low_stock(self):
        return self.stock <= self.low_stock_threshold

    @property
    def is_in_stock(self):
        return self.stock > 0

    def reduce_stock(self, qty):
        if self.stock < qty:
            raise ValueError(f"Insufficient stock for {self.name}")
        self.stock -= qty
        self.save(update_fields=['stock'])

    def restore_stock(self, qty):
        self.stock += qty
        self.save(update_fields=['stock'])


class ProductImage(models.Model):
    product    = models.ForeignKey(Product, on_delete=models.CASCADE, related_name='images')
    image      = models.ImageField(upload_to='product_images/')
    is_primary = models.BooleanField(default=False)
    order      = models.PositiveIntegerField(default=0)

    class Meta:
        db_table = 'product_images'
        ordering = ['order']


class ProductReview(models.Model):
    product    = models.ForeignKey(Product, on_delete=models.CASCADE, related_name='reviews')
    user       = models.ForeignKey('users.User', on_delete=models.CASCADE)
    rating     = models.PositiveSmallIntegerField()
    comment    = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'product_reviews'
        unique_together = [['product', 'user']]

    def save(self, *args, **kwargs):
        super().save(*args, **kwargs)
        # Recalculate product rating
        from django.db.models import Avg
        agg = ProductReview.objects.filter(product=self.product).aggregate(avg=Avg('rating'))
        self.product.rating       = round(agg['avg'] or 0, 2)
        self.product.review_count = ProductReview.objects.filter(product=self.product).count()
        self.product.save(update_fields=['rating', 'review_count'])
