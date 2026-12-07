"""The registration payload and response (contract `RegistrationRequest`/`Response`)."""

from collections.abc import Mapping

from django.conf import settings
from rest_framework import serializers

from apps.catalog.selectors import get_active_program
from apps.leads.domain import (
    CONSENT_REQUIRED,
    INVALID_PROGRAM,
    ORIENTATION,
    Channel,
    ContactMethod,
)
from apps.leads.normalization import normalize_phone

INVALID_FIRST_NAME = "Escribe tus nombres"
INVALID_LAST_NAME = "Escribe tus apellidos"
INVALID_EMAIL = "Revisa tu correo"
INVALID_PHONE = "Celular de 9 dígitos que empiece con 9"
INVALID_CHANNEL = "Canal no válido"
CHANNEL_REQUIRED = "Elige el canal de captación"
MESSAGE_TOO_LONG = "El mensaje no puede superar 500 caracteres"


def _every_error(message: str) -> dict[str, str]:
    """One message for every way a field can be wrong."""
    keys = ("required", "blank", "null", "invalid", "min_length", "max_length", "invalid_choice")
    return dict.fromkeys(keys, message)


class RegistrationSerializer(serializers.Serializer):
    """Pass `context={"staff": True}` for a registration made by a signed-in staff member.

    Staff skip the bot check and the consent field (the server records the consent, and only an
    explicit `false` is refused), must give a channel and a phone, and may send a placeholder
    email, which is stored as no email.
    """

    first_name = serializers.CharField(
        min_length=2, max_length=100, error_messages=_every_error(INVALID_FIRST_NAME)
    )
    last_name = serializers.CharField(
        min_length=2, max_length=100, error_messages=_every_error(INVALID_LAST_NAME)
    )
    email = serializers.EmailField(
        required=False,
        allow_blank=True,
        max_length=254,
        error_messages=_every_error(INVALID_EMAIL),
        help_text="Required for anonymous requests.",
    )
    phone = serializers.CharField(
        required=False,
        allow_blank=True,
        error_messages=_every_error(INVALID_PHONE),
        help_text="9-digit Peruvian mobile or +51 format. Required unless preferred_contact "
        "is email.",
    )
    program = serializers.CharField(
        error_messages=_every_error(INVALID_PROGRAM),
        help_text='Program code, or "orientacion" for "Por definir".',
    )
    channel = serializers.ChoiceField(
        choices=Channel.choices,
        default=Channel.WEB,
        allow_blank=True,
        error_messages=_every_error(INVALID_CHANNEL),
    )
    preferred_contact = serializers.ChoiceField(
        choices=ContactMethod.choices, default=ContactMethod.WHATSAPP, allow_blank=True
    )
    message = serializers.CharField(
        default="",
        allow_blank=True,
        max_length=500,
        error_messages={"max_length": MESSAGE_TOO_LONG},
    )
    consent = serializers.BooleanField(
        required=False,
        error_messages=_every_error(CONSENT_REQUIRED),
        help_text="Must be true.",
    )
    promo_opt_in = serializers.BooleanField(default=False)
    utm_source = serializers.CharField(default="", allow_blank=True, max_length=100)
    utm_medium = serializers.CharField(default="", allow_blank=True, max_length=100)
    utm_campaign = serializers.CharField(default="", allow_blank=True, max_length=100)
    turnstile_token = serializers.CharField(
        default="",
        allow_blank=True,
        help_text="Cloudflare Turnstile token. Required for anonymous requests.",
    )

    @property
    def is_staff(self) -> bool:
        return bool(self.context.get("staff"))

    def to_internal_value(self, data):
        if isinstance(data, Mapping):
            # So that the conditional rules below also run for absent fields, and every error
            # is reported at once.
            defaults = {"email": "", "phone": "", "consent": self.is_staff}
            if self.is_staff:
                defaults["channel"] = ""
            data = {**defaults, **data}
        return super().to_internal_value(data)

    def validate_email(self, value):
        if self.is_staff:
            # No email is fine, and so is the portal's placeholder `<phone>@sin-correo.local`.
            placeholder = "@" + settings.PLACEHOLDER_EMAIL_DOMAIN
            return "" if value.lower().endswith(placeholder) else value
        if not value:
            raise serializers.ValidationError(INVALID_EMAIL)
        return value

    def validate_phone(self, value):
        email_preferred = self.initial_data.get("preferred_contact") == ContactMethod.EMAIL
        if not value and email_preferred and not self.is_staff:
            return value
        if normalize_phone(value) is None:
            raise serializers.ValidationError(INVALID_PHONE)
        return value

    def validate_program(self, value):
        if value != ORIENTATION and get_active_program(value) is None:
            raise serializers.ValidationError(INVALID_PROGRAM)
        return value

    def validate_channel(self, value):
        if self.is_staff and not value:
            raise serializers.ValidationError(CHANNEL_REQUIRED)
        return value or Channel.WEB

    def validate_preferred_contact(self, value):
        return value or ContactMethod.WHATSAPP

    def validate_consent(self, value):
        if value is not True:
            raise serializers.ValidationError(CONSENT_REQUIRED)
        return value


class RegistrationResponseSerializer(serializers.Serializer):
    id = serializers.CharField(help_text="The lead's public code, e.g. PG-7K3M9Q")
    message = serializers.CharField()
