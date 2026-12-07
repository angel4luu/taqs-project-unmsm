"""The lead as the portal reads it (contract `Lead`, `Note`, `Transition`, `Consent`)."""

from drf_spectacular.utils import extend_schema_field, extend_schema_serializer
from rest_framework import serializers

from apps.leads.domain import (
    INVALID_NOTE_KIND,
    NOTE_BODY_MAX_LENGTH,
    NOTE_BODY_REQUIRED,
    NOTE_BODY_TOO_LONG,
    Channel,
    ContactMethod,
    LossReason,
    NoteKind,
    Stage,
)

ANONYMIZED = "Anonimizado"
SECONDS_PER_HOUR = 3600


class ConsentSerializer(serializers.Serializer):
    at = serializers.DateTimeField()
    version = serializers.CharField()


class NoteSerializer(serializers.Serializer):
    id = serializers.IntegerField(help_text="Opaque, unique within the lead")
    kind = serializers.ChoiceField(choices=NoteKind.choices)
    body = serializers.CharField()
    created_at = serializers.DateTimeField()
    author = serializers.CharField(source="author_label", help_text='Staff name, or "Sistema"')

    def to_representation(self, note):
        data = super().to_representation(note)
        # Automatic entries are shown as plain notes.
        data["kind"] = NoteKind.NOTE if note.is_system else note.kind
        # The row number is computed by the selector (see `_with_history`).
        data["id"] = note.ordinal
        return data


class TransitionSerializer(serializers.Serializer):
    from_stage = serializers.ChoiceField(choices=Stage.choices, allow_null=True)
    to_stage = serializers.ChoiceField(choices=Stage.choices)
    created_at = serializers.DateTimeField()
    actor = serializers.CharField(source="actor_label")
    loss_reason = serializers.ChoiceField(choices=LossReason.choices, allow_null=True)


class LeadSerializer(serializers.Serializer):
    id = serializers.CharField(source="public_id", help_text="The lead's public code")
    first_name = serializers.CharField(source="prospect.first_name")
    last_name = serializers.CharField(source="prospect.last_name")
    email = serializers.CharField(source="prospect.email_normalized", allow_null=True)
    phone = serializers.CharField(
        source="prospect.phone_e164", allow_null=True, help_text="E.164, e.g. +51987654321"
    )
    program = serializers.CharField(
        source="program.code", allow_null=True, default=None, help_text="Null means Por definir"
    )
    channel = serializers.ChoiceField(choices=Channel.choices)
    preferred_contact = serializers.ChoiceField(choices=ContactMethod.choices)
    message = serializers.CharField()
    promo_opt_in = serializers.BooleanField(source="prospect.promo_opt_in")
    stage = serializers.ChoiceField(choices=Stage.choices)
    loss_reason = serializers.ChoiceField(choices=LossReason.choices, allow_null=True)
    created_at = serializers.DateTimeField()
    last_activity_at = serializers.DateTimeField()
    first_contacted_at = serializers.DateTimeField(allow_null=True)
    first_response_hours = serializers.SerializerMethodField()
    follow_up_at = serializers.DateTimeField(allow_null=True)
    possible_duplicate = serializers.BooleanField()
    consent = serializers.SerializerMethodField()
    notes = NoteSerializer(many=True)
    transitions = TransitionSerializer(many=True)

    @extend_schema_field(serializers.FloatField(allow_null=True))
    def get_first_response_hours(self, lead):
        if lead.first_contacted_at is None:
            return None
        elapsed = lead.first_contacted_at - lead.created_at
        return round(elapsed.total_seconds() / SECONDS_PER_HOUR, 1)

    @extend_schema_field(ConsentSerializer)
    def get_consent(self, lead):
        prospect = lead.prospect
        return ConsentSerializer(
            {"at": prospect.consent_at, "version": prospect.consent_text_version}
        ).data

    def to_representation(self, lead):
        data = super().to_representation(lead)
        if lead.prospect.anonymized_at:
            data.update(
                first_name=ANONYMIZED, last_name=ANONYMIZED, email=None, phone=None, message=""
            )
        return data


class StageChangeSerializer(serializers.Serializer):
    stage = serializers.ChoiceField(
        choices=Stage.choices, error_messages={"invalid_choice": "Etapa no válida"}
    )
    loss_reason = serializers.ChoiceField(
        choices=LossReason.choices,
        required=False,
        allow_blank=True,
        allow_null=True,
        error_messages={"invalid_choice": "Motivo de no conversión no válido"},
        help_text="Required when `stage` is `lost`. Empty string or null otherwise.",
    )


# The contract's component name is `NoteRequest`.
@extend_schema_serializer(component_name="Note")
class NoteRequestSerializer(serializers.Serializer):
    kind = serializers.ChoiceField(
        choices=NoteKind.choices,
        error_messages={"invalid_choice": INVALID_NOTE_KIND, "required": INVALID_NOTE_KIND},
    )
    body = serializers.CharField(
        min_length=1,
        max_length=NOTE_BODY_MAX_LENGTH,
        error_messages={
            "blank": NOTE_BODY_REQUIRED,
            "required": NOTE_BODY_REQUIRED,
            "null": NOTE_BODY_REQUIRED,
            "min_length": NOTE_BODY_REQUIRED,
            "max_length": NOTE_BODY_TOO_LONG,
        },
        help_text="Trimmed. 1–2,000 characters.",
    )


# The contract's component name is `FollowUpRequest`.
@extend_schema_serializer(component_name="FollowUp")
class FollowUpRequestSerializer(serializers.Serializer):
    follow_up_at = serializers.DateTimeField(
        allow_null=True,
        error_messages={
            "invalid": "Fecha y hora no válidas",
            "required": "Indica la fecha del próximo seguimiento o null para quitarla",
        },
        help_text="ISO 8601. Null clears the date.",
    )
