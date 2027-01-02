"""Small aggregate endpoints for the dashboards. Counting happens in the database
(COUNT ... GROUP BY), never by loading rows into Python."""

from datetime import timedelta

from django.db.models import Count, Q
from django.utils.timezone import localdate
from drf_spectacular.utils import extend_schema, inline_serializer
from rest_framework import serializers
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.models import RoleKind
from apps.core.api import ALL_ROLES, RolePermission
from apps.core.models import Weekday, week_start
from apps.people.models import Student
from apps.tenancy.context import get_context, kind_for
from apps.tenancy.models import Membership, SchoolSettings

from .models import Attendance


class DashboardView(APIView):
    permission_classes = [RolePermission]
    read_roles = (RoleKind.ADMIN,)


@extend_schema(
    tags=["dashboard"],
    responses=inline_serializer(
        "RoleCounts", {r.value: serializers.IntegerField() for r in RoleKind}
    ),
)
class RoleCountsView(DashboardView):
    """Active people of this school per kind (admin dashboard cards)."""

    def get(self, request):
        # Count memberships, not users: the same person can be a member of several schools.
        rows = (
            Membership.objects.filter(
                school=get_context(request).school, is_active=True, user__is_active=True
            )
            .values("role__portal", "role__reach")
            .annotate(n=Count("user", distinct=True))
        )
        counts = {kind.value: 0 for kind in RoleKind}
        for row in rows:
            kind = kind_for(row["role__portal"], row["role__reach"])
            if kind is not None:  # roles with a reach that is not implemented yet have no card
                counts[kind] += row["n"]
        return Response(counts)


@extend_schema(
    tags=["dashboard"],
    responses=inline_serializer(
        "GenderCounts", {"boys": serializers.IntegerField(), "girls": serializers.IntegerField()}
    ),
)
class GenderCountsView(DashboardView):
    def get(self, request):
        counts = Student.objects.of_school(get_context(request).school).aggregate(
            boys=Count("pk", filter=Q(sex="MALE")), girls=Count("pk", filter=Q(sex="FEMALE"))
        )
        return Response(counts)


@extend_schema(
    tags=["dashboard"],
    responses=inline_serializer(
        "WeeklyAttendanceDay",
        {
            "name": serializers.CharField(),
            "present": serializers.IntegerField(),
            "absent": serializers.IntegerField(),
        },
        many=True,
    ),
)
class WeeklyAttendanceView(DashboardView):
    """Present/absent counts per working day of the school in the current week,
    within the user's scope."""

    read_roles = ALL_ROLES

    def get(self, request):
        ctx = get_context(request)
        working_days = SchoolSettings.for_school(ctx.school.pk).working_days
        sunday = week_start(localdate())
        rows = (
            Attendance.objects.for_user(ctx)
            .filter(date__range=(sunday, sunday + timedelta(days=6)))
            .values("date")
            # n_ prefix: an annotation named "present" would shadow the model field.
            .annotate(n_present=Count("pk", filter=Q(present=True)),
                      n_absent=Count("pk", filter=Q(present=False)))
        )  # fmt: skip
        by_day = {(r["date"] - sunday).days: r for r in rows}
        # Days the school does not work are left out, even if old marks exist for them.
        # by_day is keyed by days after Sunday, which is the position in Weekday.
        return Response(
            [
                {
                    "name": Weekday(day).label[:3],
                    "present": by_day.get(Weekday.values.index(day), {}).get("n_present", 0),
                    "absent": by_day.get(Weekday.values.index(day), {}).get("n_absent", 0),
                }
                for day in working_days
            ]
        )
