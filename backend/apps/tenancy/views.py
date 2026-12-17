"""School-side permission requests: the manager files them and follows their progress."""

from django.db import transaction
from django_filters import rest_framework as filters
from drf_spectacular.utils import extend_schema
from rest_framework import mixins, status, viewsets
from rest_framework.permissions import BasePermission
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.models import RoleKind
from apps.audit.services import record, snapshot
from apps.core.api import RolePermission
from apps.tenancy.context import current_school, get_context

from .actions import all_actions
from .models import PermissionRequest
from .serializers import (
    ActionTypeSerializer,
    PermissionRequestCreateSerializer,
    PermissionRequestSerializer,
)


class PermissionRequestFilter(filters.FilterSet):
    actionType = filters.CharFilter(field_name="action_type")

    class Meta:
        model = PermissionRequest
        fields = ["status"]


class PermissionRequestViewSet(
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    mixins.CreateModelMixin,
    viewsets.GenericViewSet,
):
    """/api/permission-requests/: a manager files a request and reads their school's requests.

    No update or delete: once filed, a request is only decided by the platform admin.
    """

    queryset = PermissionRequest.objects.select_related(
        "requested_by__user", "decided_by", "executed_by"
    )
    serializer_class = PermissionRequestSerializer
    filterset_class = PermissionRequestFilter
    permission_classes = [RolePermission]
    read_roles = (RoleKind.ADMIN,)
    write_roles = (RoleKind.ADMIN,)
    ordering_fields = ["created_at"]

    def get_queryset(self):
        qs = super().get_queryset()
        if getattr(self, "swagger_fake_view", False):  # drf-spectacular building the schema
            return qs.none()
        return qs.for_user(get_context(self.request))

    def can_write_object(self, ctx, obj):
        return False

    @extend_schema(
        request=PermissionRequestCreateSerializer, responses={201: PermissionRequestSerializer}
    )
    def create(self, request, *args, **kwargs):
        ctx = get_context(request)
        body = PermissionRequestCreateSerializer(
            data=request.data, context={"school": current_school(request)}
        )
        body.is_valid(raise_exception=True)
        with transaction.atomic():
            # `school` and `requested_by` come from the caller's membership, never from the body.
            obj = PermissionRequest.objects.create(
                school=ctx.school,
                requested_by=ctx.membership,
                action_type=body.validated_data["actionType"],
                target=body.validated_data["target"],
                reason=body.validated_data["reason"],
            )
            record(request, "permission_request.create", target=obj, after=snapshot(obj))
        return Response(PermissionRequestSerializer(obj).data, status=status.HTTP_201_CREATED)


class ManagerOnly(BasePermission):
    """For views that are not model lists (so they carry no `read_roles`)."""

    def has_permission(self, request, view):
        return get_context(request).kind == RoleKind.ADMIN


class ActionTypesView(APIView):
    """GET /api/permission-requests/action-types/: what a manager may ask for."""

    permission_classes = [ManagerOnly]

    @extend_schema(responses=ActionTypeSerializer(many=True), summary="Available request types")
    def get(self, request):
        return Response(ActionTypeSerializer(all_actions(), many=True).data)
