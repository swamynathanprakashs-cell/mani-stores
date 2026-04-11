from django.urls import path
from .views import (
    StoreListView, StoreDetailView, StoreRegisterView,
    MyStoreView, VendorDocumentView, VendorBankAccountView,
    VendorDashboardView,
)

urlpatterns = [
    path('',                  StoreListView.as_view(),       name='store-list'),
    path('register/',         StoreRegisterView.as_view(),   name='store-register'),
    path('my-store/',         MyStoreView.as_view(),         name='my-store'),
    path('documents/',        VendorDocumentView.as_view(),  name='vendor-docs'),
    path('bank-account/',     VendorBankAccountView.as_view(),name='vendor-bank'),
    path('dashboard/',        VendorDashboardView.as_view(), name='vendor-dashboard'),
    path('<slug:slug>/',      StoreDetailView.as_view(),     name='store-detail'),
]
