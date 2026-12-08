from django.contrib import admin

from .models import Parent, Student, Teacher

_SEARCH = ("user__username", "user__first_name", "user__last_name", "user__email")


@admin.register(Parent)
class ParentAdmin(admin.ModelAdmin):
    list_display = ("user", "phone")
    search_fields = (*_SEARCH, "phone")


@admin.register(Teacher)
class TeacherAdmin(admin.ModelAdmin):
    list_display = ("user", "phone", "sex")
    list_filter = ("sex", "subjects")
    search_fields = (*_SEARCH, "phone")


@admin.register(Student)
class StudentAdmin(admin.ModelAdmin):
    list_display = ("user", "school_class", "parent", "sex")
    list_filter = ("sex", "school_class")
    search_fields = (*_SEARCH, "phone")
