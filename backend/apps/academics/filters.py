"""django-filter FilterSets: `?supervisorId=3` etc. Query params are camelCase like the JSON."""

import django_filters as filters

from .models import SchoolClass


class SchoolClassFilter(filters.FilterSet):
    supervisorId = filters.NumberFilter(field_name="supervisor")
    gradeId = filters.NumberFilter(field_name="grade")

    class Meta:
        model = SchoolClass
        fields = []
