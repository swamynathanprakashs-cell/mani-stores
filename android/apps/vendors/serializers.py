# ── serializers.py ────────────────────────────────────────
from rest_framework import serializers
from .models import Store, VendorDocument, VendorBankAccount


class StoreSerializer(serializers.ModelSerializer):
    owner_name = serializers.CharField(source='owner.full_name', read_only=True)
    owner_phone = serializers.CharField(source='owner.phone', read_only=True)

    class Meta:
        model  = Store
        fields = [
            'id','name','slug','description','logo','banner','category',
            'status','commission_rate','address','city','pincode',
            'gstin','phone','email','rating','total_orders',
            'is_active','created_at','owner_name','owner_phone',
        ]
        read_only_fields = ['status','commission_rate','rating','total_orders','slug']


class StoreCreateSerializer(serializers.ModelSerializer):
    class Meta:
        model  = Store
        fields = ['name','description','category','address','city','pincode','gstin','phone','email','logo','banner']

    def create(self, validated_data):
        from django.utils.text import slugify
        import uuid
        user = self.context['request'].user
        slug = slugify(validated_data['name'])
        if Store.objects.filter(slug=slug).exists():
            slug = f"{slug}-{str(uuid.uuid4())[:8]}"
        store = Store.objects.create(owner=user, slug=slug, **validated_data)
        # Upgrade user role
        user.role = 'vendor'
        user.save(update_fields=['role'])
        return store


class VendorDocumentSerializer(serializers.ModelSerializer):
    class Meta:
        model  = VendorDocument
        fields = '__all__'
        read_only_fields = ['store', 'is_verified', 'uploaded_at']


class VendorBankAccountSerializer(serializers.ModelSerializer):
    class Meta:
        model  = VendorBankAccount
        fields = '__all__'
        read_only_fields = ['store', 'is_verified', 'razorpay_fund_account_id']
