from django.urls import path
from rest_framework.routers import SimpleRouter

from . import views

router = SimpleRouter()
router.register(
    "permission-requests", views.PermissionRequestViewSet, basename="permission-request"
)

urlpatterns = [
    # Declared before the router so "action-types" is not read as a request id.
    path(
        "permission-requests/action-types/",
        views.ActionTypesView.as_view(),
        name="permission-request-action-types",
    ),
    *router.urls,
]
