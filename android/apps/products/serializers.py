# ── serializers.py ────────────────────────────────────────
from rest_framework import serializers
from .models import Category, Product, ProductImage, ProductReview


class CategorySerializer(serializers.ModelSerializer):
    class Meta:
        model  = Category
        fields = ['id','name','slug','description','image','parent','is_active']


class ProductImageSerializer(serializers.ModelSerializer):
    class Meta:
        model  = ProductImage
        fields = ['id','image','is_primary','order']


class ProductSerializer(serializers.ModelSerializer):
    images       = ProductImageSerializer(many=True, read_only=True)
    store_name   = serializers.CharField(source='store.name', read_only=True)
    store_slug   = serializers.CharField(source='store.slug', read_only=True)
    category_name= serializers.CharField(source='category.name', read_only=True)
    is_in_stock  = serializers.BooleanField(read_only=True)
    is_low_stock = serializers.BooleanField(read_only=True)

    class Meta:
        model  = Product
        fields = [
            'id','name','slug','description','barcode','price','mrp',
            'discount_pct','stock','unit','is_active','is_featured',
            'rating','review_count','created_at',
            'store_name','store_slug','category_name',
            'images','is_in_stock','is_low_stock',
        ]


class ProductWriteSerializer(serializers.ModelSerializer):
    class Meta:
        model  = Product
        fields = [
            'name','description','category','barcode','price','mrp',
            'discount_pct','stock','low_stock_threshold','unit','is_active','is_featured',
        ]

    def create(self, validated_data):
        from django.utils.text import slugify
        import uuid
        store = self.context['request'].user.store
        slug  = slugify(validated_data['name'])
        if Product.objects.filter(slug=slug, store=store).exists():
            slug = f"{slug}-{str(uuid.uuid4())[:6]}"
        return Product.objects.create(store=store, slug=slug, **validated_data)


class ProductReviewSerializer(serializers.ModelSerializer):
    user_name = serializers.CharField(source='user.full_name', read_only=True)

    class Meta:
        model  = ProductReview
        fields = ['id','rating','comment','user_name','created_at']
        read_only_fields = ['user']

    def validate_rating(self, value):
        if not (1 <= value <= 5):
            raise serializers.ValidationError("Rating must be between 1 and 5.")
        return value

    def create(self, validated_data):
        validated_data['user'] = self.context['request'].user
        return super().create(validated_data)
