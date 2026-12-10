from drf_spectacular.utils import extend_schema

from apps.academics.views import LookupView

from .models import Teacher
from .serializers import TeacherLookupSerializer


@extend_schema(tags=["lookups"])
class TeacherLookupView(LookupView):
    queryset = Teacher.objects.select_related("user")
    serializer_class = TeacherLookupSerializer
