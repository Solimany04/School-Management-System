from apps.core.api import ScopedModelViewSet

from .filters import AnnouncementFilter, EventFilter
from .models import Announcement, Event
from .serializers import AnnouncementSerializer, EventSerializer


class EventViewSet(ScopedModelViewSet):
    queryset = Event.objects.select_related("school_class")
    serializer_class = EventSerializer
    filterset_class = EventFilter
    search_fields = ["title"]
    ordering_fields = ["start_time", "title"]


class AnnouncementViewSet(ScopedModelViewSet):
    queryset = Announcement.objects.select_related("school_class")
    serializer_class = AnnouncementSerializer
    filterset_class = AnnouncementFilter
    search_fields = ["title"]
    ordering_fields = ["date", "title"]
