from rest_framework import generics, status, filters
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated, AllowAny
from django_filters.rest_framework import DjangoFilterBackend

from .models import Store, VendorDocument, VendorBankAccount
from .serializers import StoreSerializer, StoreCreateSerializer, VendorDocumentSerializer, VendorBankAccountSerializer
from apps.users.models import User


class IsVendor(IsAuthenticated):
    def has_permission(self, request, view):
        return super().has_permission(request, view) and hasattr(request.user, 'store')


class StoreListView(generics.ListAPIView):
    """GET /api/vendors/ — public store listing"""
    serializer_class   = StoreSerializer
    permission_classes = [AllowAny]
    filter_backends    = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    filterset_fields   = ['category', 'city']
    search_fields      = ['name', 'description', 'category']
    ordering_fields    = ['rating', 'total_orders', 'created_at']

    def get_queryset(self):
        return Store.objects.filter(status='approved', is_active=True).select_related('owner')


class StoreDetailView(generics.RetrieveAPIView):
    """GET /api/vendors/<slug>/ — public store detail"""
    serializer_class   = StoreSerializer
    permission_classes = [AllowAny]
    lookup_field       = 'slug'

    def get_queryset(self):
        return Store.objects.filter(status='approved', is_active=True)


class StoreRegisterView(generics.CreateAPIView):
    """POST /api/vendors/register/ — register a new store"""
    serializer_class   = StoreCreateSerializer
    permission_classes = [IsAuthenticated]

    def perform_create(self, serializer):
        serializer.save()


class MyStoreView(generics.RetrieveUpdateAPIView):
    """GET/PATCH /api/vendors/my-store/ — vendor manages own store"""
    permission_classes = [IsVendor]

    def get_serializer_class(self):
        if self.request.method in ['PUT', 'PATCH']:
            return StoreCreateSerializer
        return StoreSerializer

    def get_object(self):
        return self.request.user.store


class VendorDocumentView(generics.ListCreateAPIView):
    """GET/POST /api/vendors/documents/ — upload KYC docs"""
    serializer_class   = VendorDocumentSerializer
    permission_classes = [IsVendor]

    def get_queryset(self):
        return VendorDocument.objects.filter(store=self.request.user.store)

    def perform_create(self, serializer):
        serializer.save(store=self.request.user.store)


class VendorBankAccountView(generics.RetrieveUpdateAPIView):
    """GET/PUT /api/vendors/bank-account/ — vendor bank account"""
    serializer_class   = VendorBankAccountSerializer
    permission_classes = [IsVendor]

    def get_object(self):
        obj, _ = VendorBankAccount.objects.get_or_create(store=self.request.user.store)
        return obj

    def perform_update(self, serializer):
        serializer.save(store=self.request.user.store)


class VendorDashboardView(APIView):
    """GET /api/vendors/dashboard/ — sales stats for vendor"""
    permission_classes = [IsVendor]

    def get(self, request):
        from django.utils import timezone
        from apps.orders.models import Order, OrderItem
        from django.db.models import Sum, Count

        store  = request.user.store
        today  = timezone.now().date()
        month_start = today.replace(day=1)

        orders_today = Order.objects.filter(
            items__product__store=store,
            created_at__date=today,
            status__in=['confirmed','packed','dispatched','delivered']
        ).distinct()

        orders_month = Order.objects.filter(
            items__product__store=store,
            created_at__date__gte=month_start,
            status='delivered'
        ).distinct()

        # Weekly revenue (last 7 days)
        from datetime import timedelta
        weekly = []
        for i in range(6, -1, -1):
            day = today - timedelta(days=i)
            rev = OrderItem.objects.filter(
                product__store=store,
                order__created_at__date=day,
                order__status='delivered'
            ).aggregate(total=Sum('subtotal'))['total'] or 0
            weekly.append({'date': str(day), 'revenue': float(rev)})

        pending_orders = Order.objects.filter(
            items__product__store=store,
            status='confirmed'
        ).distinct().count()

        return Response({
            'store_name':       store.name,
            'status':           store.status,
            'today_orders':     orders_today.count(),
            'today_revenue':    float(orders_today.aggregate(
                                    total=Sum('items__subtotal'))['total'] or 0),
            'month_revenue':    float(orders_month.aggregate(
                                    total=Sum('items__subtotal'))['total'] or 0),
            'pending_orders':   pending_orders,
            'total_orders':     store.total_orders,
            'rating':           float(store.rating),
            'weekly_revenue':   weekly,
        })
