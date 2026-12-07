"""Read-only lead view for superusers, for support (R18).

Stage changes and notes are made through the staff API, never here.
"""

from django.contrib import admin

from apps.leads.models import FollowUpNote, Lead, StageTransition


class ReadOnlyInline(admin.TabularInline):
    extra = 0
    can_delete = False

    def has_add_permission(self, request, obj=None):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


class FollowUpNoteInline(ReadOnlyInline):
    model = FollowUpNote
    fields = ("created_at", "kind", "is_system", "author_label", "body")
    readonly_fields = fields


class StageTransitionInline(ReadOnlyInline):
    model = StageTransition
    fields = ("created_at", "from_stage", "to_stage", "loss_reason", "actor_label")
    readonly_fields = fields


@admin.register(Lead)
class LeadAdmin(admin.ModelAdmin):
    list_display = ("public_id", "stage", "program", "channel", "created_at")
    list_filter = ("stage", "channel", "cycle")
    search_fields = ("public_id",)
    list_select_related = ("program",)
    inlines = [FollowUpNoteInline, StageTransitionInline]
    # Personal data lives in `Prospect`, which has no admin of its own.
    exclude = ("prospect",)

    def _superuser(self, request):
        return request.user.is_active and request.user.is_superuser

    def has_module_permission(self, request):
        return self._superuser(request)

    def has_view_permission(self, request, obj=None):
        return self._superuser(request)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

    def get_actions(self, request):
        return {}
