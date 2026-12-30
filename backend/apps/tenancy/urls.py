from django.urls import path
from rest_framework.routers import SimpleRouter

from . import views

router = SimpleRouter()
router.register(
    "permission-requests", views.PermissionRequestViewSet, basename="permission-request"
)

urlpatterns = [
    # "school" is singular: it is always the caller's own, so there is no list and no id.
    path("school/", views.CurrentSchoolView.as_view(), name="current-school"),
    path("school/settings/", views.SchoolSettingsView.as_view(), name="school-settings"),
    # Declared before the router so "action-types" is not read as a request id.
    path(
        "permission-requests/action-types/",
        views.ActionTypesView.as_view(),
        name="permission-request-action-types",
    ),
    *router.urls,
]
