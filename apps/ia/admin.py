"""Director management of admission facts (T022). Access comes from model permissions granted to
the Director group in migration 0001; every write goes through `ia.services`."""

from django import forms
from django.contrib import admin, messages
from django.core.exceptions import ValidationError
from django.db import models

from apps.ia.models import AdmissionFact, AssistantUsage, ModelVersion
from apps.ia.services import (
    approve_admission_fact,
    revoke_admission_fact,
    save_admission_fact,
    validate_admission_fact,
)


class AdmissionFactForm(forms.ModelForm):
    def _post_clean(self):
        # Run the service's validation (official source, cycle fields) as form errors.
        super()._post_clean()
        if not self.errors:
            try:
                validate_admission_fact(self.instance)
            except ValidationError as exc:
                self._update_errors(exc)


@admin.register(AdmissionFact)
class AdmissionFactAdmin(admin.ModelAdmin):
    form = AdmissionFactForm
    list_display = ("title", "topic", "source_checked_at", "approved_at", "active")
    list_filter = ("topic", "active", ("approved_at", admin.EmptyFieldListFilter))
    search_fields = ("title", "body")
    readonly_fields = ("approved_at", "approved_by", "created_at", "updated_at")
    fieldsets = [
        (None, {"fields": ("topic", "title", "body", "active")}),
        ("Fuente oficial", {"fields": ("source_url", "source_title", "source_checked_at")}),
        (
            "Cronograma de un proceso",
            {"fields": ("cycle_code", "registration_opens", "registration_closes")},
        ),
        ("Aprobación", {"fields": ("approved_at", "approved_by", "created_at", "updated_at")}),
    ]
    formfield_overrides = {models.URLField: {"assume_scheme": "https"}}
    actions = ["approve", "revoke"]

    def has_delete_permission(self, request, obj=None):
        # Deactivate instead, so the history of what was public stays reviewable.
        return False

    def has_approve_permission(self, request):
        return request.user.has_perm("ia.approve_admissionfact")

    def save_model(self, request, obj, form, change):
        save_admission_fact(obj, actor=request.user)

    @admin.action(description="Aprobar los datos seleccionados", permissions=["approve"])
    def approve(self, request, queryset):
        approved = 0
        for fact in queryset:
            try:
                approve_admission_fact(fact, actor=request.user)
                approved += 1
            except ValidationError:
                self.message_user(
                    request, f"«{fact.title}» no se pudo aprobar: revisa sus datos.", messages.ERROR
                )
        if approved:
            self.message_user(request, f"{approved} dato(s) aprobado(s).", messages.SUCCESS)

    @admin.action(description="Retirar la aprobación", permissions=["approve"])
    def revoke(self, request, queryset):
        for fact in queryset:
            revoke_admission_fact(fact, actor=request.user)
        self.message_user(request, "Aprobación retirada.", messages.SUCCESS)


@admin.register(AssistantUsage)
class AssistantUsageAdmin(admin.ModelAdmin):
    """Aggregate monthly Gemini usage across all models. Read-only; no visitor-level detail."""

    list_display = (
        "month",
        "provider",
        "llm_count",
        "faq_count",
        "error_count",
        "timeout_count",
        "spent_usd",
        "reserved_usd",
        "cap_reached_at",
    )
    readonly_fields = list_display + ("updated_at",)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(ModelVersion)
class ModelVersionAdmin(admin.ModelAdmin):
    """Published prediction models (feature 002). Read-only: training publishes them."""

    list_display = ("version", "trained_at", "is_active", "roc_auc", "origin")
    readonly_fields = ("version", "trained_at", "is_active", "roc_auc", "origin", "created_at")
    exclude = ("card",)

    @admin.display(description="ROC AUC")
    def roc_auc(self, obj):
        return obj.card.get("metricas", {}).get("roc_auc")

    @admin.display(description="origen de los datos")
    def origin(self, obj):
        return obj.card.get("datos", {}).get("origen")

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
