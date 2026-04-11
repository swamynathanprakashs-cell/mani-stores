from django.urls import path
from .views import (
    CategoryListView, ProductListView, ProductDetailView,
    BarcodeLookupView, VendorProductListView, VendorProductDetailView,
    ProductImageUploadView, ProductReviewListCreateView, FeaturedProductsView,
)

urlpatterns = [
    path('',                                CategoryListView.as_view(),     name='category-list'),
    path('list/',                           ProductListView.as_view(),      name='product-list'),
    path('featured/',                       FeaturedProductsView.as_view(), name='featured-products'),
    path('barcode/',                        BarcodeLookupView.as_view(),    name='barcode-lookup'),
    path('my-products/',                    VendorProductListView.as_view(),    name='my-products'),
    path('my-products/<int:pk>/',           VendorProductDetailView.as_view(),  name='my-product-detail'),
    path('<int:pk>/',                       ProductDetailView.as_view(),    name='product-detail'),
    path('<int:pk>/images/',               ProductImageUploadView.as_view(),name='product-images'),
    path('<int:pk>/reviews/',              ProductReviewListCreateView.as_view(), name='product-reviews'),
]
