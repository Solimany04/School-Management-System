from django.urls import path

from . import dashboard

urlpatterns = [
    path("counts/", dashboard.RoleCountsView.as_view(), name="dashboard-counts"),
    path("gender-counts/", dashboard.GenderCountsView.as_view(), name="dashboard-gender"),
    path(
        "weekly-attendance/",
        dashboard.WeeklyAttendanceView.as_view(),
        name="dashboard-weekly-attendance",
    ),
]
