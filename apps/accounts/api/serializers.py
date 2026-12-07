"""The sign-in payload and response (contract `TokenRequest`/`TokenResponse`)."""

from django.contrib.auth import authenticate
from drf_spectacular.utils import extend_schema_serializer
from rest_framework import serializers
from rest_framework_simplejwt.serializers import PasswordField, TokenObtainSerializer
from rest_framework_simplejwt.settings import api_settings
from rest_framework_simplejwt.tokens import AccessToken

from apps.accounts.services import record_login, role_for
from apps.core.exceptions import InvalidCredentials

ROLES = ["personal", "director"]


# The contract's component names are `TokenRequest` and `TokenResponse`.
@extend_schema_serializer(component_name="Token")
class StaffTokenSerializer(TokenObtainSerializer):
    """`username` carries the email: it is the frontend's field name (R3)."""

    token_class = AccessToken

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        del self.fields[self.username_field]
        self.fields["username"] = serializers.CharField(write_only=True, help_text="Staff email")
        self.fields["password"] = PasswordField(trim_whitespace=False)

    def validate(self, attrs):
        # `authenticate` returns None for a wrong password, an unknown email or an inactive
        # account. Every refusal raises the same error.
        user = authenticate(
            request=self.context.get("request"),
            email=attrs["username"].lower(),
            password=attrs["password"],
        )
        role = role_for(user)
        if role is None:
            raise InvalidCredentials()
        if api_settings.UPDATE_LAST_LOGIN:
            record_login(user)
        return {"access": str(self.get_token(user)), "name": user.display_name, "role": role}


class TokenResponseSerializer(serializers.Serializer):
    access = serializers.CharField(help_text="JWT, valid 8 hours")
    name = serializers.CharField()
    role = serializers.ChoiceField(choices=ROLES)
