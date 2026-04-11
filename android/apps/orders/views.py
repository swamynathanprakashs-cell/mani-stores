from rest_framework import generics, status
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated
from django.db import transaction
from django.utils import timezone

from .models import Cart, CartItem, Order, OrderItem, OrderStatusHistory
from .serializers import (
    CartSerializer, CartItemWriteSerializer,
    OrderSerializer, PlaceOrderSerializer
)
from apps.notifications.utils import send_push_notification
from apps.vendors.views import IsVendor


class CartView(APIView):
    """GET /api/orders/cart/ — view cart"""
    permission_classes = [IsAuthenticated]

    def get(self, request):
        cart, _ = Cart.objects.get_or_create(user=request.user)
        return Response(CartSerializer(cart).data)


class CartItemAddView(APIView):
    """POST /api/orders/cart/add/ — add or update item in cart"""
    permission_classes = [IsAuthenticated]

    def post(self, request):
        serializer = CartItemWriteSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        cart, _ = Cart.objects.get_or_create(user=request.user)
        product  = serializer.validated_data['product']
        quantity = serializer.validated_data['quantity']

        item, created = CartItem.objects.get_or_create(cart=cart, product=product)
        item.quantity = quantity
        item.save()

        return Response(CartSerializer(cart).data, status=status.HTTP_200_OK)


class CartItemRemoveView(APIView):
    """DELETE /api/orders/cart/remove/<item_id>/"""
    permission_classes = [IsAuthenticated]

    def delete(self, request, item_id):
        try:
            cart = request.user.cart
            CartItem.objects.filter(id=item_id, cart=cart).delete()
            return Response(CartSerializer(cart).data)
        except Cart.DoesNotExist:
            return Response({'error': 'Cart not found.'}, status=404)


class CartClearView(APIView):
    """DELETE /api/orders/cart/clear/"""
    permission_classes = [IsAuthenticated]

    def delete(self, request):
        try:
            request.user.cart.items.all().delete()
        except Cart.DoesNotExist:
            pass
        return Response({'message': 'Cart cleared.'})


class PlaceOrderView(APIView):
    """POST /api/orders/place/ — convert cart to order"""
    permission_classes = [IsAuthenticated]

    @transaction.atomic
    def post(self, request):
        serializer = PlaceOrderSerializer(data=request.data, context={'request': request})
        serializer.is_valid(raise_exception=True)

        address        = serializer.validated_data['address_id']
        payment_method = serializer.validated_data['payment_method']
        notes          = serializer.validated_data.get('notes', '')
        cart           = serializer.validated_data['cart']
        cart_items     = cart.items.select_related('product__store').all()

        # Validate stock for all items before creating order
        for item in cart_items:
            if item.quantity > item.product.stock:
                return Response(
                    {'error': f"'{item.product.name}' only has {item.product.stock} units left."},
                    status=status.HTTP_400_BAD_REQUEST
                )

        # Calculate totals
        subtotal       = sum(item.product.price * item.quantity for item in cart_items)
        delivery_charge= 0  # Free delivery (configurable)
        total_amount   = subtotal + delivery_charge

        # Create Order
        order = Order.objects.create(
            user             = request.user,
            order_number     = Order.generate_order_number(),
            status           = Order.STATUS_PENDING,
            payment_method   = payment_method,
            payment_status   = Order.PAY_STATUS_PENDING,
            delivery_address = address.full_address,
            delivery_city    = address.city,
            delivery_pincode = address.pincode,
            subtotal         = subtotal,
            delivery_charge  = delivery_charge,
            total_amount     = total_amount,
            notes            = notes,
        )

        # Create OrderItems and deduct stock
        for item in cart_items:
            OrderItem.objects.create(
                order      = order,
                product    = item.product,
                store      = item.product.store,
                quantity   = item.quantity,
                unit_price = item.product.price,
            )
            item.product.reduce_stock(item.quantity)

        # Clear cart
        cart.items.all().delete()

        # If COD — confirm immediately
        if payment_method == 'cod':
            order.status = Order.STATUS_CONFIRMED
            order.payment_status = Order.PAY_STATUS_PENDING  # collected on delivery
            order.save()
            OrderStatusHistory.objects.create(
                order=order, old_status=Order.STATUS_PENDING,
                new_status=Order.STATUS_CONFIRMED, changed_by=request.user,
                note='COD order auto-confirmed'
            )
            # Notify vendor(s)
            _notify_vendors_new_order(order)

        return Response(OrderSerializer(order).data, status=status.HTTP_201_CREATED)


class OrderListView(generics.ListAPIView):
    """GET /api/orders/ — customer order history"""
    serializer_class   = OrderSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        return Order.objects.filter(user=self.request.user).prefetch_related(
            'items__product', 'items__store'
        )


class OrderDetailView(generics.RetrieveAPIView):
    """GET /api/orders/<order_number>/"""
    serializer_class   = OrderSerializer
    permission_classes = [IsAuthenticated]
    lookup_field       = 'order_number'

    def get_queryset(self):
        return Order.objects.filter(user=self.request.user).prefetch_related(
            'items__product', 'items__store'
        )


class CancelOrderView(APIView):
    """POST /api/orders/<order_number>/cancel/"""
    permission_classes = [IsAuthenticated]

    @transaction.atomic
    def post(self, request, order_number):
        try:
            order = Order.objects.get(order_number=order_number, user=request.user)
        except Order.DoesNotExist:
            return Response({'error': 'Order not found.'}, status=404)

        if order.status not in [Order.STATUS_PENDING, Order.STATUS_CONFIRMED]:
            return Response(
                {'error': f"Cannot cancel order in '{order.status}' status."},
                status=status.HTTP_400_BAD_REQUEST
            )

        old_status    = order.status
        order.status  = Order.STATUS_CANCELLED
        order.save()

        # Restore stock
        for item in order.items.select_related('product').all():
            item.product.restore_stock(item.quantity)

        OrderStatusHistory.objects.create(
            order=order, old_status=old_status,
            new_status=Order.STATUS_CANCELLED, changed_by=request.user,
            note='Cancelled by customer'
        )

        # Notify customer
        send_push_notification(
            request.user, 'Order Cancelled',
            f'Your order {order.order_number} has been cancelled.',
            data={'type': 'order_cancelled', 'order_number': order.order_number}
        )

        return Response(OrderSerializer(order).data)


# ── Vendor Order Management ────────────────────────────────

class VendorOrderListView(generics.ListAPIView):
    """GET /api/orders/vendor/ — vendor sees their orders"""
    serializer_class   = OrderSerializer
    permission_classes = [IsVendor]

    def get_queryset(self):
        store = self.request.user.store
        status_filter = self.request.query_params.get('status')
        qs = Order.objects.filter(
            items__store=store
        ).distinct().prefetch_related('items__product', 'items__store')
        if status_filter:
            qs = qs.filter(status=status_filter)
        return qs


class VendorUpdateOrderStatusView(APIView):
    """POST /api/orders/vendor/<order_number>/status/ — vendor updates status"""
    permission_classes = [IsVendor]

    VALID_TRANSITIONS = {
        Order.STATUS_CONFIRMED:  [Order.STATUS_PACKED],
        Order.STATUS_PACKED:     [Order.STATUS_DISPATCHED],
        Order.STATUS_DISPATCHED: [Order.STATUS_DELIVERED],
    }

    @transaction.atomic
    def post(self, request, order_number):
        new_status = request.data.get('status')
        try:
            order = Order.objects.get(
                order_number=order_number,
                items__store=request.user.store
            )
        except Order.DoesNotExist:
            return Response({'error': 'Order not found.'}, status=404)

        allowed = self.VALID_TRANSITIONS.get(order.status, [])
        if new_status not in allowed:
            return Response(
                {'error': f"Cannot move order from '{order.status}' to '{new_status}'."},
                status=status.HTTP_400_BAD_REQUEST
            )

        old_status   = order.status
        order.status = new_status
        if new_status == Order.STATUS_DELIVERED:
            order.delivered_at   = timezone.now()
            order.payment_status = Order.PAY_STATUS_PAID  # COD collected
            # Trigger payout calculation
            _trigger_vendor_payout(order)
        order.save()

        OrderStatusHistory.objects.create(
            order=order, old_status=old_status,
            new_status=new_status, changed_by=request.user
        )

        # Notify customer
        messages = {
            Order.STATUS_PACKED:     ('Order Packed', f'Your order {order.order_number} is packed and ready.'),
            Order.STATUS_DISPATCHED: ('Out for Delivery', f'Your order {order.order_number} is on the way!'),
            Order.STATUS_DELIVERED:  ('Order Delivered', f'Your order {order.order_number} has been delivered.'),
        }
        if new_status in messages:
            title, body = messages[new_status]
            send_push_notification(
                order.user, title, body,
                data={'type': 'order_status', 'order_number': order.order_number, 'status': new_status}
            )

        return Response(OrderSerializer(order).data)


# ── Helpers ────────────────────────────────────────────────

def _notify_vendors_new_order(order):
    """Send FCM push to each vendor that has items in this order"""
    vendor_users = set()
    for item in order.items.select_related('store__owner').all():
        vendor_users.add(item.store.owner)
    for vendor in vendor_users:
        send_push_notification(
            vendor, 'New Order!',
            f'You have a new order {order.order_number} — Rs.{order.total_amount}',
            data={'type': 'new_order', 'order_number': order.order_number}
        )


def _trigger_vendor_payout(order):
    """Calculate and create payout record for each vendor"""
    from apps.payments.models import VendorPayout
    from django.conf import settings
    from django.db.models import Sum

    stores = set(item.store for item in order.items.select_related('store').all())
    for store in stores:
        store_items = order.items.filter(store=store)
        gross = store_items.aggregate(total=Sum('subtotal'))['total'] or 0
        commission_rate = store.commission_rate / 100
        commission = round(float(gross) * commission_rate, 2)
        net = round(float(gross) - commission, 2)

        VendorPayout.objects.create(
            store=store, order=order,
            gross_amount=gross,
            commission=commission,
            net_amount=net,
        )
        # Update store order count
        store.total_orders += 1
        store.save(update_fields=['total_orders'])
