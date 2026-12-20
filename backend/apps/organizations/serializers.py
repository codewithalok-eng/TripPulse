from rest_framework import serializers

from apps.organizations.models import (
    Invitation,
    Organization,
    OrganizationMembership,
    Role,
    RoleCode,
)


class RoleSerializer(serializers.ModelSerializer):
    class Meta:
        model = Role
        fields = ("id", "code", "name", "description", "permissions")
        read_only_fields = fields


class OrganizationSerializer(serializers.ModelSerializer):
    class Meta:
        model = Organization
        fields = (
            "id",
            "name",
            "slug",
            "status",
            "contact_email",
            "phone",
            "country",
            "created_at",
            "updated_at",
        )
        read_only_fields = ("id", "slug", "status", "created_at", "updated_at")


class OrganizationCreateSerializer(serializers.Serializer):
    name = serializers.CharField(max_length=200)
    slug = serializers.SlugField(max_length=220, required=False, allow_blank=True)
    contact_email = serializers.EmailField(max_length=255, required=False, allow_blank=True, default="")
    phone = serializers.CharField(max_length=32, required=False, allow_blank=True, default="")
    country = serializers.CharField(max_length=100, required=False, allow_blank=True, default="India")


class OrganizationUpdateSerializer(serializers.Serializer):
    name = serializers.CharField(max_length=200, required=False)
    contact_email = serializers.EmailField(max_length=255, required=False, allow_blank=True)
    phone = serializers.CharField(max_length=32, required=False, allow_blank=True)
    country = serializers.CharField(max_length=100, required=False)


class OrganizationMembershipSerializer(serializers.ModelSerializer):
    user_email = serializers.EmailField(source="user.email", read_only=True)
    user_full_name = serializers.CharField(source="user.full_name", read_only=True)
    role_code = serializers.CharField(source="role.code", read_only=True)
    role_name = serializers.CharField(source="role.name", read_only=True)

    class Meta:
        model = OrganizationMembership
        fields = (
            "id",
            "organization",
            "user",
            "user_email",
            "user_full_name",
            "role_code",
            "role_name",
            "is_active",
            "joined_at",
        )
        read_only_fields = fields


class MyOrganizationMembershipSerializer(serializers.ModelSerializer):
    organization = OrganizationSerializer(read_only=True)
    role = RoleSerializer(read_only=True)

    class Meta:
        model = OrganizationMembership
        fields = ("id", "organization", "role", "is_active", "joined_at")
        read_only_fields = fields


class InvitationCreateSerializer(serializers.Serializer):
    email = serializers.EmailField(max_length=255)
    role_code = serializers.ChoiceField(choices=RoleCode.choices)


class InvitationSerializer(serializers.ModelSerializer):
    role_code = serializers.CharField(source="role.code", read_only=True)
    invited_by_email = serializers.EmailField(source="invited_by.email", read_only=True)

    class Meta:
        model = Invitation
        fields = (
            "id",
            "organization",
            "email",
            "role_code",
            "invited_by_email",
            "status",
            "expires_at",
            "accepted_at",
            "created_at",
        )
        read_only_fields = fields


class InvitationAcceptSerializer(serializers.Serializer):
    token = serializers.CharField(max_length=255)


class MembershipUpdateSerializer(serializers.Serializer):
    role_code = serializers.ChoiceField(choices=RoleCode.choices, required=False)
    is_active = serializers.BooleanField(required=False)
