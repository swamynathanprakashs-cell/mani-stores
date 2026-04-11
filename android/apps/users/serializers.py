from rest_framework import serializers
from django.utils import timezone
from .models import User, OTP, Address


class SendOTPSerializer(serializers.Serializer):
    phone = serializers.RegexField(
        regex=r'^\+?91?\d{10}$',
        error_messages={'invalid': 'Enter a valid Indian mobile number.'}
    )


class VerifyOTPSerializer(serializers.Serializer):
    phone = serializers.CharField()
    otp   = serializers.CharField(min_length=4, max_length=10)

    def validate(self, data):
        try:
            otp_obj = OTP.objects.filter(
                phone=data['phone'],
                code=data['otp'],
                is_used=False
            ).latest('created_at')
        except OTP.DoesNotExist:
            raise serializers.ValidationError({'otp': 'Invalid OTP.'})

        if otp_obj.is_expired:
            raise serializers.ValidationError({'otp': 'OTP has expired. Please request a new one.'})

        data['otp_obj'] = otp_obj
        return data


class UserSerializer(serializers.ModelSerializer):
    class Meta:
        model  = User
        fields = ['id', 'phone', 'email', 'full_name', 'role', 'avatar', 'date_joined']
        read_only_fields = ['phone', 'role', 'date_joined']


class UserUpdateSerializer(serializers.ModelSerializer):
    class Meta:
        model  = User
        fields = ['full_name', 'email', 'avatar', 'fcm_token']


class AddressSerializer(serializers.ModelSerializer):
    class Meta:
        model  = Address
        fields = '__all__'
        read_only_fields = ['user']

    def create(self, validated_data):
        validated_data['user'] = self.context['request'].user
        return super().create(validated_data)
