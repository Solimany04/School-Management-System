from django.contrib import admin

from .models import Announcement, Event


@admin.register(Event)
class EventAdmin(admin.ModelAdmin):
    list_display = ("title", "school_class", "start_time", "end_time")
    list_filter = ("school_class",)
    search_fields = ("title",)


@admin.register(Announcement)
class AnnouncementAdmin(admin.ModelAdmin):
    list_display = ("title", "school_class", "date")
    list_filter = ("school_class",)
    search_fields = ("title",)
