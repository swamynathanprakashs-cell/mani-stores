from rest_framework import generics, status, filters
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated, AllowAny
from django_filters.rest_framework import DjangoFilterBackend
from django.core.cache import cache

from .models import Category, Product, ProductImage, ProductReview
from .serializers import (
    CategorySerializer, ProductSerializer, ProductWriteSerializer,
    ProductImageSerializer, ProductReviewSerializer
)
from apps.vendors.views import IsVendor


class CategoryListView(generics.ListAPIView):
    """GET /api/products/categories/ — public"""
    serializer_class   = CategorySerializer
    permission_classes = [AllowAny]
    queryset           = Category.objects.filter(is_active=True, parent=None).prefetch_related('children')


class ProductListView(generics.ListAPIView):
    """GET /api/products/ — public product listing with filters"""
    serializer_class   = ProductSerializer
    permission_classes = [AllowAny]
    filter_backends    = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    filterset_fields   = ['category', 'store', 'is_featured']
    search_fields      = ['name', 'description', 'barcode']
    ordering_fields    = ['price', 'rating', 'created_at']

    def get_queryset(self):
        qs = Product.objects.filter(
            is_active=True,
            store__status='approved',
            store__is_active=True,
        ).select_related('store', 'category').prefetch_related('images')

        min_price = self.request.query_params.get('min_price')
        max_price = self.request.query_params.get('max_price')
        if min_price:
            qs = qs.filter(price__gte=min_price)
        if max_price:
            qs = qs.filter(price__lte=max_price)
        return qs


class ProductDetailView(generics.RetrieveAPIView):
    """GET /api/products/<id>/ — public"""
    serializer_class   = ProductSerializer
    permission_classes = [AllowAny]

    def get_queryset(self):
        return Product.objects.filter(is_active=True).select_related('store','category').prefetch_related('images')


class BarcodeLookupView(APIView):
    """GET /api/products/barcode/?code=<barcode> — scan-and-go lookup"""
    permission_classes = [IsAuthenticated]

    def get(self, request):
        code = request.query_params.get('code', '').strip()
        if not code:
            return Response({'error': 'Barcode is required.'}, status=400)
        try:
            product = Product.objects.select_related('store','category').get(
                barcode=code, is_active=True, store__status='approved'
            )
            return Response(ProductSerializer(product).data)
        except Product.DoesNotExist:
            return Response({'error': 'Product not found.'}, status=404)


class VendorProductListView(generics.ListCreateAPIView):
    """GET/POST /api/products/my-products/ — vendor manages own products"""
    permission_classes = [IsVendor]

    def get_serializer_class(self):
        if self.request.method == 'POST':
            return ProductWriteSerializer
        return ProductSerializer

    def get_queryset(self):
        return Product.objects.filter(store=self.request.user.store).select_related('category').prefetch_related('images')


class VendorProductDetailView(generics.RetrieveUpdateDestroyAPIView):
    """GET/PATCH/DELETE /api/products/my-products/<id>/ — vendor"""
    permission_classes = [IsVendor]

    def get_serializer_class(self):
        if self.request.method in ['PUT', 'PATCH', 'DELETE']:
            return ProductWriteSerializer
        return ProductSerializer

    def get_queryset(self):
        return Product.objects.filter(store=self.request.user.store)


class ProductImageUploadView(generics.CreateAPIView):
    """POST /api/products/<id>/images/ — upload product image"""
    serializer_class   = ProductImageSerializer
    permission_classes = [IsVendor]

    def perform_create(self, serializer):
        product = Product.objects.get(pk=self.kwargs['pk'], store=self.request.user.store)
        serializer.save(product=product)


class ProductReviewListCreateView(generics.ListCreateAPIView):
    """GET/POST /api/products/<id>/reviews/"""
    serializer_class = ProductReviewSerializer

    def get_permissions(self):
        if self.request.method == 'GET':
            return [AllowAny()]
        return [IsAuthenticated()]

    def get_queryset(self):
        return ProductReview.objects.filter(product_id=self.kwargs['pk']).select_related('user')

    def perform_create(self, serializer):
        product = Product.objects.get(pk=self.kwargs['pk'])
        serializer.save(product=product)


class FeaturedProductsView(generics.ListAPIView):
    """GET /api/products/featured/ — homepage featured products (cached)"""
    serializer_class   = ProductSerializer
    permission_classes = [AllowAny]

    def get_queryset(self):
        cache_key = 'featured_products'
        cached    = cache.get(cache_key)
        if cached:
            return cached
        qs = Product.objects.filter(
            is_featured=True, is_active=True, store__status='approved'
        ).select_related('store','category').prefetch_related('images')[:20]
        cache.set(cache_key, list(qs), 300)  # 5 min cache
        return qs
