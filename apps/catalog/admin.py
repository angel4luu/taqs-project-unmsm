"""Catalog back-office for superusers and the Director group (FR-024, R18).

Access comes from model permissions, granted to the group in migration 0003.
"""

from django.contrib import admin, messages
from django.db import models

from apps.catalog.models import AdmissionCycle, Program
from apps.catalog.services import set_current_cycle


class NoDeleteAdmin(admin.ModelAdmin):
    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(Program)
class ProgramAdmin(NoDeleteAdmin):
    list_display = ("code", "name", "degree", "area", "active")
    list_filter = ("degree", "active")
    search_fields = ("code", "name", "short_name")
    # A link typed without a scheme is an HTTPS link.
    formfield_overrides = {models.URLField: {"assume_scheme": "https"}}


@admin.register(AdmissionCycle)
class AdmissionCycleAdmin(NoDeleteAdmin):
    list_display = ("code", "registration_opens", "registration_closes", "is_current")
    search_fields = ("code",)
    # Changed only through the action below, which calls the service.
    readonly_fields = ("is_current",)
    actions = ["make_current"]

    @admin.action(description="Marcar como proceso actual", permissions=["change"])
    def make_current(self, request, queryset):
        if queryset.count() != 1:
            self.message_user(
                request, "Selecciona un solo proceso de admisión.", level=messages.ERROR
            )
            return
        cycle = set_current_cycle(queryset.get())
        self.message_user(request, f"{cycle.code} es ahora el proceso actual.", messages.SUCCESS)
