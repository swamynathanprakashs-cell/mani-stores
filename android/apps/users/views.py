from rest_framework import generics, status
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.throttling import ScopedRateThrottle
from rest_framework_simplejwt.tokens import RefreshToken
from django.conf import settings

from .models import User, OTP, Address
from .serializers import (
    SendOTPSerializer, VerifyOTPSerializer,
    UserSerializer, UserUpdateSerializer, AddressSerializer
)


def _send_otp_sms(phone, code):
    """
    Hook: replace with Twilio / MSG91 / Fast2SMS in production.
    In development, OTP is printed to console and returned in response.
    """
    print(f"[DEV] OTP for {phone}: {code}")


class SendOTPView(APIView):
    """POST /api/auth/otp/send/ — send OTP to phone number"""
    permission_classes = [AllowAny]
    throttle_scope     = 'otp'

    def post(self, request):
        serializer = SendOTPSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        phone = serializer.validated_data['phone']

        otp_obj = OTP.generate(phone)
        _send_otp_sms(phone, otp_obj.code)

        response_data = {'message': 'OTP sent successfully.', 'phone': phone}
        # In DEBUG mode expose OTP so devs/testers can use it without SMS
        if settings.DEBUG:
            response_data['otp'] = otp_obj.code

        return Response(response_data, status=status.HTTP_200_OK)


class VerifyOTPView(APIView):
    """POST /api/auth/otp/verify/ — verify OTP and return JWT tokens"""
    permission_classes = [AllowAny]

    def post(self, request):
        serializer = VerifyOTPSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        phone   = serializer.validated_data['phone']
        otp_obj = serializer.validated_data['otp_obj']

        # Mark OTP used
        otp_obj.is_used = True
        otp_obj.save()

        # Get or create user
        user, created = User.objects.get_or_create(phone=phone)

        # Issue JWT
        refresh = RefreshToken.for_user(user)
        return Response({
            'access':   str(refresh.access_token),
            'refresh':  str(refresh),
            'user':     UserSerializer(user).data,
            'is_new':   created,
        }, status=status.HTTP_200_OK)


class LogoutView(APIView):
    """POST /api/auth/logout/ — blacklist refresh token"""
    permission_classes = [IsAuthenticated]

    def post(self, request):
        try:
            refresh_token = request.data['refresh']
            token = RefreshToken(refresh_token)
            token.blacklist()
            return Response({'message': 'Logged out successfully.'})
        except Exception:
            return Response({'error': 'Invalid token.'}, status=status.HTTP_400_BAD_REQUEST)


class ProfileView(generics.RetrieveUpdateAPIView):
    """GET/PATCH /api/auth/profile/"""
    permission_classes = [IsAuthenticated]

    def get_object(self):
        return self.request.user

    def get_serializer_class(self):
        if self.request.method in ['PUT', 'PATCH']:
            return UserUpdateSerializer
        return UserSerializer


class FCMTokenUpdateView(APIView):
    """POST /api/auth/fcm-token/ — update device FCM token"""
    permission_classes = [IsAuthenticated]

    def post(self, request):
        token = request.data.get('fcm_token', '')
        request.user.fcm_token = token
        request.user.save(update_fields=['fcm_token'])
        return Response({'message': 'FCM token updated.'})


class AddressListCreateView(generics.ListCreateAPIView):
    """GET/POST /api/auth/addresses/"""
    serializer_class   = AddressSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        return Address.objects.filter(user=self.request.user)


class AddressDetailView(generics.RetrieveUpdateDestroyAPIView):
    """GET/PATCH/DELETE /api/auth/addresses/<id>/"""
    serializer_class   = AddressSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        return Address.objects.filter(user=self.request.user)
