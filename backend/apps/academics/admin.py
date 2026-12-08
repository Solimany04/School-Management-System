from django.contrib import admin

from .models import Assignment, Attendance, Exam, Grade, Lesson, Result, SchoolClass, Subject

admin.site.register([Grade, Subject])


@admin.register(SchoolClass)
class SchoolClassAdmin(admin.ModelAdmin):
    list_display = ("name", "grade", "capacity", "supervisor")
    list_filter = ("grade",)
    search_fields = ("name",)


@admin.register(Lesson)
class LessonAdmin(admin.ModelAdmin):
    list_display = ("name", "school_class", "subject", "teacher", "day", "start_time", "end_time")
    list_filter = ("day", "school_class", "subject")
    search_fields = ("name",)


@admin.register(Exam)
class ExamAdmin(admin.ModelAdmin):
    list_display = ("title", "lesson", "start_time", "end_time")
    search_fields = ("title",)


@admin.register(Assignment)
class AssignmentAdmin(admin.ModelAdmin):
    list_display = ("title", "lesson", "start_date", "due_date")
    search_fields = ("title",)


@admin.register(Result)
class ResultAdmin(admin.ModelAdmin):
    list_display = ("student", "score", "exam", "assignment")
    search_fields = ("student__user__last_name", "student__user__username")


@admin.register(Attendance)
class AttendanceAdmin(admin.ModelAdmin):
    list_display = ("student", "lesson", "date", "present")
    list_filter = ("present", "date")
