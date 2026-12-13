from django.contrib import admin

from .models import School, SchoolSettings


@admin.register(School)
class SchoolAdmin(admin.ModelAdmin):
    list_display = ("slug", "display_name", "status", "timezone", "contract_end")
    list_filter = ("status",)
    search_fields = ("slug",)


@admin.register(SchoolSettings)
class SchoolSettingsAdmin(admin.ModelAdmin):
    list_display = ("school", "default_language")
