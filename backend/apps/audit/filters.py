"""`?action=update&targetType=academics.lesson&actor=3&dateFrom=2026-12-01&dateTo=2026-12-31`."""

import django_filters as filters

from .models import AuditLog


class AuditLogFilter(filters.FilterSet):
    targetType = filters.CharFilter(field_name="target_type")
    targetId = filters.CharFilter(field_name="target_id")
    actor = filters.NumberFilter(field_name="actor_user")
    # Whole days, both ends included (`from`/`to` are awkward names in Python and in a URL).
    dateFrom = filters.DateFilter(field_name="at", lookup_expr="date__gte")
    dateTo = filters.DateFilter(field_name="at", lookup_expr="date__lte")

    class Meta:
        model = AuditLog
        fields = ["action"]


class PlatformAuditLogFilter(AuditLogFilter):
    # A school id ("3") or its slug ("demo-a").
    school = filters.CharFilter(method="filter_school")

    def filter_school(self, queryset, name, value):
        # Slugs always contain a letter (see validate_slug), so all digits can only be an id.
        if value.isdigit():
            return queryset.filter(school_id=int(value))
        return queryset.filter(school__slug=value)

    class Meta(AuditLogFilter.Meta):
        fields = [*AuditLogFilter.Meta.fields, "school"]
