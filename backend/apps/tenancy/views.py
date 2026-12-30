"""School-side tenancy endpoints: the current school and its settings, and permission requests
(the manager files them and follows their progress)."""

from django.db import transaction
from django_filters import rest_framework as filters
from drf_spectacular.utils import extend_schema
from rest_framework import mixins, status, viewsets
from rest_framework.permissions import BasePermission
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.models import RoleKind
from apps.audit.services import diff, record, snapshot
from apps.core.api import RolePermission
from apps.tenancy.context import current_school, get_context

from .actions import all_actions
from .models import PermissionRequest, SchoolSettings
from .serializers import (
    ActionTypeSerializer,
    CurrentSchoolSerializer,
    PermissionRequestCreateSerializer,
    PermissionRequestSerializer,
    SchoolSettingsSerializer,
    SchoolSettingsUpdateSerializer,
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


class CurrentSchoolView(APIView):
    """GET /api/school/: any member reads their own school.

    There is no id in the URL: the school always comes from the caller's membership, so
    nobody can ask for another school. `current_school` answers 403 when there is none.
    """

    @extend_schema(responses=CurrentSchoolSerializer, summary="The current school")
    def get(self, request):
        school = current_school(request)
        context = {"kind": get_context(request).kind}
        return Response(CurrentSchoolSerializer(school, context=context).data)


class SchoolSettingsView(APIView):
    """PATCH /api/school/settings/: the manager changes their school's settings."""

    permission_classes = [ManagerOnly]

    @extend_schema(
        request=SchoolSettingsUpdateSerializer,
        responses=SchoolSettingsSerializer,
        summary="Change school settings",
    )
    def patch(self, request):
        school = current_school(request)
        # One transaction: the change and its audit row are saved together or not at all.
        with transaction.atomic():
            # select_for_update locks the row, so two edits at once cannot mix up the diff.
            settings, _ = SchoolSettings.objects.select_for_update().get_or_create(school=school)
            before = snapshot(settings)
            body = SchoolSettingsUpdateSerializer(settings, data=request.data, partial=True)
            body.is_valid(raise_exception=True)
            body.save()
            changed_before, changed_after = diff(before, snapshot(settings))
            if changed_before or changed_after:
                record(
                    request, "school.settings.update", target=settings,
                    before=changed_before, after=changed_after,
                )  # fmt: skip
        context = {"kind": get_context(request).kind}
        return Response(SchoolSettingsSerializer(settings, context=context).data)
