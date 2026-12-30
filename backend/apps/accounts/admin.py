from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

from .models import User


@admin.register(User)
class AccountUserAdmin(UserAdmin):
    # Extend the stock user admin with our one extra flag. A user's schools and roles are
    # edited as Memberships (Tenancy section).
    list_display = (*UserAdmin.list_display, "is_platform_admin")
    list_filter = (*UserAdmin.list_filter, "is_platform_admin")
    fieldsets = (
        *UserAdmin.fieldsets,
        ("Platform", {"fields": ("is_platform_admin", "is_demo_readonly")}),
    )
