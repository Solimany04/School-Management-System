"""Small aggregate endpoints for the dashboards. Counting happens in the database
(COUNT ... GROUP BY), never by loading rows into Python."""

from datetime import timedelta

from django.db.models import Count, Q
from django.utils.timezone import localdate
from drf_spectacular.utils import extend_schema, inline_serializer
from rest_framework import serializers
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.models import Role, User
from apps.core.api import ALL_ROLES, RolePermission
from apps.core.models import Weekday, week_start
from apps.people.models import Student

from .models import Attendance

WEEKDAY_NAMES = [day.label[:3] for day in Weekday]  # Sun..Thu


class DashboardView(APIView):
    permission_classes = [RolePermission]
    read_roles = (Role.ADMIN,)


@extend_schema(
    tags=["dashboard"],
    responses=inline_serializer("RoleCounts", {r.value: serializers.IntegerField() for r in Role}),
)
class RoleCountsView(DashboardView):
    """Active users per role (admin dashboard cards)."""

    def get(self, request):
        rows = User.objects.filter(is_active=True).values("role").annotate(n=Count("id"))
        counts = {role.value: 0 for role in Role} | {r["role"]: r["n"] for r in rows}
        return Response(counts)


@extend_schema(
    tags=["dashboard"],
    responses=inline_serializer(
        "GenderCounts", {"boys": serializers.IntegerField(), "girls": serializers.IntegerField()}
    ),
)
class GenderCountsView(DashboardView):
    def get(self, request):
        counts = Student.objects.active().aggregate(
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
    """Present/absent counts per school day (Sunday..Thursday) of the current week,
    within the user's scope."""

    read_roles = ALL_ROLES

    def get(self, request):
        sunday = week_start(localdate())
        rows = (
            Attendance.objects.for_user(request.user)
            .filter(date__range=(sunday, sunday + timedelta(days=len(Weekday) - 1)))
            .values("date")
            # n_ prefix: an annotation named "present" would shadow the model field.
            .annotate(n_present=Count("pk", filter=Q(present=True)),
                      n_absent=Count("pk", filter=Q(present=False)))
        )  # fmt: skip
        by_day = {(r["date"] - sunday).days: r for r in rows}
        return Response(
            [
                {
                    "name": name,
                    "present": by_day.get(i, {}).get("n_present", 0),
                    "absent": by_day.get(i, {}).get("n_absent", 0),
                }
                for i, name in enumerate(WEEKDAY_NAMES)
            ]
        )
