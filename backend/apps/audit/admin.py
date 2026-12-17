from django.contrib import admin

from .models import AuditLog


@admin.register(AuditLog)
class AuditLogAdmin(admin.ModelAdmin):
    """Read-only: the log is history, so the admin can look but never add, change or delete."""

    list_display = ("at", "school", "actor_label", "action", "target_type", "target_label")
    list_filter = ("school", "action")
    search_fields = ("actor_label", "target_label", "target_id", "request_id")
    date_hierarchy = "at"

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
