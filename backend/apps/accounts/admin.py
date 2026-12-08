from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

from .models import User


@admin.register(User)
class AccountUserAdmin(UserAdmin):
    # Extend the stock user admin: show/filter by role, and ask for it when adding a user.
    list_display = (*UserAdmin.list_display, "role")
    list_filter = (*UserAdmin.list_filter, "role")
    fieldsets = (*UserAdmin.fieldsets, ("School", {"fields": ("role",)}))
    add_fieldsets = (*UserAdmin.add_fieldsets, ("School", {"fields": ("role",)}))
