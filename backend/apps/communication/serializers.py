from rest_framework import serializers

from apps.academics.models import SchoolClass
from apps.academics.serializers import ClassNameSerializer
from apps.core.api import CleanModelSerializer, SchoolScopedPrimaryKeyRelatedField

from .models import Announcement, Event


class _ClassNoticeSerializer(CleanModelSerializer):
    # null classId = school-wide
    classId = SchoolScopedPrimaryKeyRelatedField(
        source="school_class", queryset=SchoolClass.objects.all(), allow_null=True, required=False
    )

    def get_fields(self):
        fields = super().get_fields()
        fields["class"] = ClassNameSerializer(
            source="school_class", read_only=True, allow_null=True
        )
        return fields


class EventSerializer(_ClassNoticeSerializer):
    startTime = serializers.DateTimeField(source="start_time")
    endTime = serializers.DateTimeField(source="end_time")

    class Meta:
        model = Event
        fields = ["id", "title", "description", "startTime", "endTime", "classId"]


class AnnouncementSerializer(_ClassNoticeSerializer):
    class Meta:
        model = Announcement
        fields = ["id", "title", "description", "date", "classId"]
