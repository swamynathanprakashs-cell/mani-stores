from django.urls import path
from .views import (
    CartView, CartItemAddView, CartItemRemoveView, CartClearView,
    PlaceOrderView, OrderListView, OrderDetailView, CancelOrderView,
    VendorOrderListView, VendorUpdateOrderStatusView,
)

urlpatterns = [
    # Cart
    path('cart/',                   CartView.as_view(),           name='cart'),
    path('cart/add/',               CartItemAddView.as_view(),    name='cart-add'),
    path('cart/remove/<int:item_id>/', CartItemRemoveView.as_view(), name='cart-remove'),
    path('cart/clear/',             CartClearView.as_view(),      name='cart-clear'),

    # Orders — customer
    path('place/',                  PlaceOrderView.as_view(),     name='place-order'),
    path('',                        OrderListView.as_view(),      name='order-list'),
    path('<str:order_number>/',     OrderDetailView.as_view(),    name='order-detail'),
    path('<str:order_number>/cancel/', CancelOrderView.as_view(), name='cancel-order'),

    # Orders — vendor
    path('vendor/',                 VendorOrderListView.as_view(),         name='vendor-orders'),
    path('vendor/<str:order_number>/status/', VendorUpdateOrderStatusView.as_view(), name='vendor-order-status'),
]
