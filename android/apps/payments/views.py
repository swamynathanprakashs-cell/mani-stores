import hmac, hashlib, json
import razorpay
from django.conf import settings
from django.db import transaction
from django.views.decorators.csrf import csrf_exempt
from django.utils.decorators import method_decorator
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated, AllowAny
from rest_framework import generics, serializers, status

from .models import Payment, VendorPayout
from apps.orders.models import Order, OrderStatusHistory
from apps.orders.views import _notify_vendors_new_order, _trigger_vendor_payout
from apps.notifications.utils import send_push_notification


def _razorpay_client():
    return razorpay.Client(auth=(settings.RAZORPAY_KEY_ID, settings.RAZORPAY_KEY_SECRET))


class RazorpayCreateOrderView(APIView):
    """
    POST /api/payments/razorpay/create/
    Called after PlaceOrderView — creates a Razorpay order for the payment sheet.
    Body: { "order_number": "ORD-12345678" }
    """
    permission_classes = [IsAuthenticated]

    def post(self, request):
        order_number = request.data.get('order_number')
        try:
            order = Order.objects.get(
                order_number=order_number,
                user=request.user,
                payment_method='razorpay',
                payment_status=Order.PAY_STATUS_PENDING,
            )
        except Order.DoesNotExist:
            return Response({'error': 'Order not found or already paid.'}, status=404)

        # Amount in paise (INR smallest unit)
        amount_paise = int(order.total_amount * 100)

        client = _razorpay_client()
        rz_order = client.order.create({
            'amount':   amount_paise,
            'currency': 'INR',
            'receipt':  order.order_number,
            'notes':    {'order_number': order.order_number},
        })

        # Persist Razorpay order ID
        payment, _ = Payment.objects.get_or_create(order=order)
        payment.razorpay_order_id = rz_order['id']
        payment.amount            = order.total_amount
        payment.save()

        return Response({
            'razorpay_order_id': rz_order['id'],
            'razorpay_key':      settings.RAZORPAY_KEY_ID,
            'amount':            amount_paise,
            'currency':          'INR',
            'order_number':      order.order_number,
            'customer_name':     request.user.full_name,
            'customer_phone':    request.user.phone,
            'customer_email':    request.user.email,
        })


class RazorpayVerifyView(APIView):
    """
    POST /api/payments/razorpay/verify/
    Called from Android after Razorpay payment success.
    Body: { razorpay_order_id, razorpay_payment_id, razorpay_signature, order_number }
    """
    permission_classes = [IsAuthenticated]

    @transaction.atomic
    def post(self, request):
        rz_order_id   = request.data.get('razorpay_order_id', '')
        rz_payment_id = request.data.get('razorpay_payment_id', '')
        rz_signature  = request.data.get('razorpay_signature', '')
        order_number  = request.data.get('order_number', '')

        # Verify HMAC-SHA256 signature
        message = f"{rz_order_id}|{rz_payment_id}".encode()
        expected = hmac.new(
            settings.RAZORPAY_KEY_SECRET.encode(), message, hashlib.sha256
        ).hexdigest()

        if not hmac.compare_digest(expected, rz_signature):
            return Response({'error': 'Payment verification failed. Signature mismatch.'}, status=400)

        try:
            order   = Order.objects.get(order_number=order_number, user=request.user)
            payment = Payment.objects.get(order=order, razorpay_order_id=rz_order_id)
        except (Order.DoesNotExist, Payment.DoesNotExist):
            return Response({'error': 'Order or payment record not found.'}, status=404)

        # Update payment
        payment.razorpay_payment_id = rz_payment_id
        payment.razorpay_signature  = rz_signature
        payment.status              = Payment.STATUS_SUCCESS
        payment.save()

        # Update order
        old_status         = order.status
        order.status       = Order.STATUS_CONFIRMED
        order.payment_status = Order.PAY_STATUS_PAID
        order.save()

        OrderStatusHistory.objects.create(
            order=order, old_status=old_status,
            new_status=Order.STATUS_CONFIRMED, changed_by=request.user,
            note=f'Razorpay payment verified: {rz_payment_id}'
        )

        # Notify vendors
        _notify_vendors_new_order(order)

        # Confirm to customer
        send_push_notification(
            request.user,
            'Payment Successful',
            f'Order {order.order_number} confirmed! We are preparing your items.',
            data={'type': 'payment_success', 'order_number': order.order_number}
        )

        return Response({
            'message':      'Payment verified. Order confirmed.',
            'order_number': order.order_number,
            'status':       order.status,
        })


@method_decorator(csrf_exempt, name='dispatch')
class RazorpayWebhookView(APIView):
    """
    POST /api/payments/razorpay/webhook/
    Razorpay server-to-server webhook for payment events.
    Must be registered in Razorpay dashboard.
    """
    permission_classes = [AllowAny]

    def post(self, request):
        webhook_secret = settings.RAZORPAY_KEY_SECRET
        received_sig   = request.headers.get('X-Razorpay-Signature', '')
        body           = request.body

        expected = hmac.new(webhook_secret.encode(), body, hashlib.sha256).hexdigest()
        if not hmac.compare_digest(expected, received_sig):
            return Response({'error': 'Invalid signature'}, status=400)

        payload = json.loads(body)
        event   = payload.get('event')

        if event == 'payment.failed':
            entity   = payload['payload']['payment']['entity']
            order_id = entity.get('order_id')
            try:
                payment = Payment.objects.select_related('order').get(razorpay_order_id=order_id)
                payment.status         = Payment.STATUS_FAILED
                payment.failure_reason = entity.get('error_description', '')
                payment.save()
                payment.order.payment_status = Order.PAY_STATUS_FAILED
                payment.order.save()
            except Payment.DoesNotExist:
                pass

        return Response({'status': 'ok'})


class VendorPayoutListView(generics.ListAPIView):
    """GET /api/payments/payouts/ — vendor payout history"""
    permission_classes = [IsAuthenticated]

    class PayoutSerializer(serializers.ModelSerializer):
        order_number = serializers.CharField(source='order.order_number', read_only=True)
        store_name   = serializers.CharField(source='store.name', read_only=True)

        class Meta:
            model  = VendorPayout
            fields = [
                'id','order_number','store_name','gross_amount',
                'commission','net_amount','status','created_at','processed_at'
            ]

    serializer_class = PayoutSerializer

    def get_queryset(self):
        try:
            store = self.request.user.store
            return VendorPayout.objects.filter(store=store).select_related('order').order_by('-created_at')
        except Exception:
            return VendorPayout.objects.none()


class VendorEarningsSummaryView(APIView):
    """GET /api/payments/earnings/ — vendor earnings summary"""
    permission_classes = [IsAuthenticated]

    def get(self, request):
        from django.db.models import Sum
        try:
            store = request.user.store
        except Exception:
            return Response({'error': 'Not a vendor.'}, status=403)

        payouts = VendorPayout.objects.filter(store=store)
        total_gross  = payouts.aggregate(t=Sum('gross_amount'))['t'] or 0
        total_comm   = payouts.aggregate(t=Sum('commission'))['t'] or 0
        total_net    = payouts.aggregate(t=Sum('net_amount'))['t'] or 0
        pending      = payouts.filter(status='pending').aggregate(t=Sum('net_amount'))['t'] or 0

        return Response({
            'total_gross':     float(total_gross),
            'total_commission':float(total_comm),
            'total_net':       float(total_net),
            'pending_payout':  float(pending),
            'commission_rate': float(store.commission_rate),
        })
