from django.contrib import admin

from .models import Membership, PermissionRequest, Role, School, SchoolSettings


@admin.register(School)
class SchoolAdmin(admin.ModelAdmin):
    list_display = ("slug", "display_name", "status", "timezone", "contract_end")
    list_filter = ("status",)
    search_fields = ("slug",)


@admin.register(SchoolSettings)
class SchoolSettingsAdmin(admin.ModelAdmin):
    list_display = ("school", "default_language")


@admin.register(Role)
class RoleAdmin(admin.ModelAdmin):
    list_display = ("code", "school", "portal", "reach", "is_default")
    list_filter = ("school", "portal", "reach")


@admin.register(Membership)
class MembershipAdmin(admin.ModelAdmin):
    list_display = ("user", "school", "role", "is_active", "joined_on", "left_on")
    list_filter = ("school", "role", "is_active")
    search_fields = ("user__username",)
    raw_id_fields = ("user",)


@admin.register(PermissionRequest)
class PermissionRequestAdmin(admin.ModelAdmin):
    list_display = ("id", "school", "action_type", "status", "requested_by", "created_at")
    list_filter = ("status", "action_type", "school")
    # Read-only: requests are decided and executed through the platform API, which audit-logs
    # every step. Editing one here would bypass that.

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
