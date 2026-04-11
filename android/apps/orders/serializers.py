# ── serializers.py ────────────────────────────────────────
from rest_framework import serializers
from .models import Cart, CartItem, Order, OrderItem, OrderStatusHistory
from apps.products.serializers import ProductSerializer


class CartItemSerializer(serializers.ModelSerializer):
    product  = ProductSerializer(read_only=True)
    subtotal = serializers.DecimalField(max_digits=10, decimal_places=2, read_only=True)

    class Meta:
        model  = CartItem
        fields = ['id','product','quantity','subtotal']


class CartItemWriteSerializer(serializers.ModelSerializer):
    class Meta:
        model  = CartItem
        fields = ['product','quantity']

    def validate(self, data):
        product  = data['product']
        quantity = data['quantity']
        if not product.is_active or product.store.status != 'approved':
            raise serializers.ValidationError("Product is not available.")
        if quantity > product.stock:
            raise serializers.ValidationError(f"Only {product.stock} units in stock.")
        return data


class CartSerializer(serializers.ModelSerializer):
    items      = CartItemSerializer(many=True, read_only=True)
    total      = serializers.DecimalField(max_digits=10, decimal_places=2, read_only=True)
    item_count = serializers.IntegerField(read_only=True)

    class Meta:
        model  = Cart
        fields = ['id','items','total','item_count','updated_at']


class OrderItemSerializer(serializers.ModelSerializer):
    product_name  = serializers.CharField(source='product.name', read_only=True)
    store_name    = serializers.CharField(source='store.name', read_only=True)

    class Meta:
        model  = OrderItem
        fields = ['id','product_name','store_name','quantity','unit_price','subtotal','vendor_status']


class OrderSerializer(serializers.ModelSerializer):
    items         = OrderItemSerializer(many=True, read_only=True)
    customer_name = serializers.CharField(source='user.full_name', read_only=True)
    customer_phone= serializers.CharField(source='user.phone', read_only=True)

    class Meta:
        model  = Order
        fields = [
            'id','order_number','status','payment_method','payment_status',
            'delivery_address','delivery_city','delivery_pincode',
            'subtotal','delivery_charge','total_amount','notes',
            'created_at','updated_at','delivered_at',
            'items','customer_name','customer_phone',
        ]


class PlaceOrderSerializer(serializers.Serializer):
    address_id     = serializers.IntegerField()
    payment_method = serializers.ChoiceField(choices=['razorpay','cod'])
    notes          = serializers.CharField(required=False, allow_blank=True)

    def validate_address_id(self, value):
        from apps.users.models import Address
        user = self.context['request'].user
        try:
            return Address.objects.get(pk=value, user=user)
        except Address.DoesNotExist:
            raise serializers.ValidationError("Address not found.")

    def validate(self, data):
        user = self.context['request'].user
        cart, _ = Cart.objects.get_or_create(user=user)
        if not cart.items.exists():
            raise serializers.ValidationError("Cart is empty.")
        data['cart'] = cart
        return data
