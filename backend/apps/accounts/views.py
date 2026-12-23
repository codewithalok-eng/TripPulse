from uuid import UUID

from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.views import TokenRefreshView

from apps.accounts.serializers import (
    ForgotPasswordRequestSerializer,
    LoginRequestSerializer,
    LoginResponseSerializer,
    LogoutRequestSerializer,
    MessageResponseSerializer,
    RegisterRequestSerializer,
    ResendVerificationRequestSerializer,
    ResetPasswordRequestSerializer,
    UserActivationSerializer,
    UserPublicSerializer,
    VerifyEmailRequestSerializer,
)
from apps.accounts.services import (
    login_user,
    logout_user,
    register_user,
    request_password_reset,
    resend_verification_email,
    reset_password,
    set_user_active_status,
    verify_email,
)
from common.permissions import IsSuperAdmin


class RegisterView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []

    @extend_schema(request=RegisterRequestSerializer, responses={201: UserPublicSerializer})
    def post(self, request: Request) -> Response:
        serializer = RegisterRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = register_user(**serializer.validated_data)
        return Response(UserPublicSerializer(user).data, status=status.HTTP_201_CREATED)


class VerifyEmailView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []

    @extend_schema(request=VerifyEmailRequestSerializer, responses={200: UserPublicSerializer})
    def post(self, request: Request) -> Response:
        serializer = VerifyEmailRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = verify_email(
            token=serializer.validated_data["token"],
            email=serializer.validated_data["email"],
            otp=serializer.validated_data["otp"],
        )
        return Response(UserPublicSerializer(user).data, status=status.HTTP_200_OK)


class ResendVerificationView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []

    @extend_schema(request=ResendVerificationRequestSerializer, responses={200: MessageResponseSerializer})
    def post(self, request: Request) -> Response:
        serializer = ResendVerificationRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        resend_verification_email(email=serializer.validated_data["email"])
        return Response(
            {"message": "If an unverified account exists for that email, a verification link has been sent."},
            status=status.HTTP_200_OK,
        )


class LoginView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []

    @extend_schema(request=LoginRequestSerializer, responses={200: LoginResponseSerializer})
    def post(self, request: Request) -> Response:
        serializer = LoginRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        payload = login_user(**serializer.validated_data)
        return Response(
            {
                "access": payload["access"],
                "refresh": payload["refresh"],
                "user": UserPublicSerializer(payload["user"]).data,
            },
            status=status.HTTP_200_OK,
        )


class LogoutView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(request=LogoutRequestSerializer, responses={200: MessageResponseSerializer})
    def post(self, request: Request) -> Response:
        serializer = LogoutRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        logout_user(refresh_token=serializer.validated_data["refresh"])
        return Response({"message": "Successfully logged out."}, status=status.HTTP_200_OK)


class ForgotPasswordView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []

    @extend_schema(request=ForgotPasswordRequestSerializer, responses={200: MessageResponseSerializer})
    def post(self, request: Request) -> Response:
        serializer = ForgotPasswordRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        request_password_reset(email=serializer.validated_data["email"])
        return Response(
            {"message": "If an active account exists for that email, a password reset link has been sent."},
            status=status.HTTP_200_OK,
        )


class ResetPasswordView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []

    @extend_schema(request=ResetPasswordRequestSerializer, responses={200: MessageResponseSerializer})
    def post(self, request: Request) -> Response:
        serializer = ResetPasswordRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        reset_password(**serializer.validated_data)
        return Response({"message": "Password has been reset successfully."}, status=status.HTTP_200_OK)


class MeView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(responses={200: UserPublicSerializer})
    def get(self, request: Request) -> Response:
        return Response(UserPublicSerializer(request.user).data, status=status.HTTP_200_OK)


class UserActivationView(APIView):
    permission_classes = [IsAuthenticated, IsSuperAdmin]

    @extend_schema(request=UserActivationSerializer, responses={200: UserPublicSerializer})
    def patch(self, request: Request, user_id: UUID) -> Response:
        serializer = UserActivationSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        updated = set_user_active_status(
            actor=request.user,  # type: ignore[arg-type]
            target_user_id=user_id,
            is_active=serializer.validated_data["is_active"],
        )
        return Response(UserPublicSerializer(updated).data, status=status.HTTP_200_OK)


class CustomTokenRefreshView(TokenRefreshView):
    """JWT refresh endpoint documented under /api/v1/auth/token/refresh/."""
