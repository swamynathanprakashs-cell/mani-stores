from django.urls import path
from rest_framework_simplejwt.views import TokenRefreshView
from .views import (
    SendOTPView, VerifyOTPView, LogoutView,
    ProfileView, FCMTokenUpdateView,
    AddressListCreateView, AddressDetailView,
)

urlpatterns = [
    path('otp/send/',     SendOTPView.as_view(),     name='otp-send'),
    path('otp/verify/',   VerifyOTPView.as_view(),   name='otp-verify'),
    path('token/refresh/',TokenRefreshView.as_view(),name='token-refresh'),
    path('logout/',       LogoutView.as_view(),      name='logout'),
    path('profile/',      ProfileView.as_view(),     name='profile'),
    path('fcm-token/',    FCMTokenUpdateView.as_view(), name='fcm-token'),
    path('addresses/',          AddressListCreateView.as_view(), name='address-list'),
    path('addresses/<int:pk>/', AddressDetailView.as_view(),    name='address-detail'),
]
