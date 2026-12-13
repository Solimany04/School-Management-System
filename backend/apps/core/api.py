"""Building blocks shared by every CRUD endpoint."""

from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import transaction
from django.db.models import ProtectedError
from rest_framework import serializers, status, viewsets
from rest_framework.exceptions import APIException
from rest_framework.permissions import SAFE_METHODS, BasePermission

from apps.accounts.models import Role
from apps.tenancy.context import current_school
from apps.tenancy.models import TenantModel

ALL_ROLES = tuple(Role)


class Conflict(APIException):
    status_code = status.HTTP_409_CONFLICT
    default_detail = "This row is still in use and cannot be deleted."
    default_code = "conflict"


class RolePermission(BasePermission):
    """Reads need a role in `view.read_roles`, writes a role in `view.write_roles`.

    This is the coarse check (which role may call the endpoint at all). Which ROWS a
    user may touch is decided by the scoped queryset: a row outside it is a 404.
    """

    def has_permission(self, request, view):
        user = request.user
        if not (user and user.is_authenticated):
            return False
        roles = view.read_roles if request.method in SAFE_METHODS else view.write_roles
        return user.role in roles

    def has_object_permission(self, request, view, obj):
        # Hook for "teacher may edit only rows of their own lessons" (later PRs).
        if request.method in SAFE_METHODS:
            return True
        return view.can_write_object(request.user, obj)


class ScopedModelViewSet(viewsets.ModelViewSet):
    """list / retrieve / create / update / partial_update / destroy, role-scoped.

    Subclasses set `queryset` (with select_related/prefetch for the list shape),
    `serializer_class`, and optionally `read_roles` / `write_roles`.
    """

    permission_classes = [RolePermission]
    read_roles = ALL_ROLES
    write_roles = (Role.ADMIN,)

    def get_queryset(self):
        qs = super().get_queryset()
        if getattr(self, "swagger_fake_view", False):  # drf-spectacular building the schema
            return qs.none()
        return qs.for_user(self.request.user)

    def can_write_object(self, user, obj):
        return True

    def perform_create(self, serializer):
        # `school` is never an API field: the server decides it. save(**kwargs) merges the
        # extra values into validated_data, so they reach the model before full_clean().
        model = serializer.Meta.model
        if issubclass(model, TenantModel):
            serializer.save(school=current_school(self.request))
        else:
            serializer.save()  # teachers and parents are global (no school) in v1.1

    def perform_destroy(self, instance):
        try:
            instance.delete()
        except ProtectedError as e:
            # on_delete=PROTECT fired: say what still points here instead of a 500.
            blockers = sorted({str(obj._meta.verbose_name_plural) for obj in e.protected_objects})
            raise Conflict(f"Cannot delete: it still has {', '.join(blockers)}.") from e


class CleanModelSerializer(serializers.ModelSerializer):
    """ModelSerializer that runs `Model.full_clean()` before saving.

    `save()` alone skips `clean()` and constraint checks, so without this the
    lesson-overlap / capacity / one-source rules would surface as 500s (or not at all).
    Errors come back as a normal 400 keyed by the API field name (e.g. `classId`).
    Many-to-many values are set after the row exists, inside the same transaction.
    """

    def create(self, validated_data):
        m2m = self._pop_m2m(validated_data)
        return self._save(self.Meta.model(**validated_data), m2m)

    def update(self, instance, validated_data):
        m2m = self._pop_m2m(validated_data)
        for attr, value in validated_data.items():
            setattr(instance, attr, value)
        return self._save(instance, m2m)

    def _pop_m2m(self, data):
        opts = self.Meta.model._meta
        names = {f.name for f in opts.get_fields() if f.many_to_many}
        return {k: data.pop(k) for k in list(data) if k in names}

    @transaction.atomic
    def _save(self, instance, m2m):
        try:
            instance.full_clean()
        except DjangoValidationError as e:
            raise serializers.ValidationError(api_errors(self, e)) from e
        instance.save()
        for name, value in m2m.items():
            getattr(instance, name).set(value)
        return instance


def api_errors(serializer, error):
    """Turn a Django ValidationError into DRF's `{apiField: [messages]}` shape.

    Model errors are keyed by model field (`school_class`, `first_name`); the client only
    knows API names (`classId`, `name`), so map them using each field's `source`.
    """
    to_api = {
        f.source.split(".")[-1]: name for name, f in serializer.fields.items() if not f.read_only
    }
    if not hasattr(error, "error_dict"):
        return {"non_field_errors": error.messages}
    out = {}
    for field, messages in error.message_dict.items():
        key = "non_field_errors" if field == "__all__" else to_api.get(field, field)
        out.setdefault(key, []).extend(messages)
    return out
