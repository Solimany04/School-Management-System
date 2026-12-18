from django.contrib import admin

from .models import Membership, Role, School, SchoolSettings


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
