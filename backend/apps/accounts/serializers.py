from rest_framework import serializers

from apps.accounts.models import User


class UserPublicSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = (
            "id",
            "email",
            "full_name",
            "is_active",
            "is_email_verified",
            "email_verified_at",
            "is_super_admin",
            "created_at",
        )
        read_only_fields = fields


class RegisterRequestSerializer(serializers.Serializer):
    email = serializers.EmailField(max_length=255)
    password = serializers.CharField(write_only=True, min_length=10, max_length=128)
    full_name = serializers.CharField(max_length=255, required=False, allow_blank=True, default="")


class VerifyEmailRequestSerializer(serializers.Serializer):
    token = serializers.CharField(max_length=255, required=False, allow_blank=True, default="")
    email = serializers.EmailField(max_length=255, required=False, allow_blank=True, default="")
    otp = serializers.CharField(max_length=12, required=False, allow_blank=True, default="")

    def validate(self, attrs: dict[str, str]) -> dict[str, str]:
        token = attrs.get("token", "").strip()
        email = attrs.get("email", "").strip()
        otp = attrs.get("otp", "").strip()
        if not token and not (email and otp):
            raise serializers.ValidationError(
                "Provide either a verification token or both email and 6-digit OTP."
            )
        attrs["token"] = token
        attrs["email"] = email
        attrs["otp"] = otp
        return attrs


class ResendVerificationRequestSerializer(serializers.Serializer):
    email = serializers.EmailField(max_length=255)


class LoginRequestSerializer(serializers.Serializer):
    email = serializers.EmailField(max_length=255)
    password = serializers.CharField(write_only=True, max_length=128)


class LoginResponseSerializer(serializers.Serializer):
    access = serializers.CharField()
    refresh = serializers.CharField()
    user = UserPublicSerializer()


class LogoutRequestSerializer(serializers.Serializer):
    refresh = serializers.CharField()


class ForgotPasswordRequestSerializer(serializers.Serializer):
    email = serializers.EmailField(max_length=255)


class ResetPasswordRequestSerializer(serializers.Serializer):
    token = serializers.CharField(max_length=255)
    new_password = serializers.CharField(write_only=True, min_length=10, max_length=128)


class UserActivationSerializer(serializers.Serializer):
    is_active = serializers.BooleanField()


class MessageResponseSerializer(serializers.Serializer):
    message = serializers.CharField()
