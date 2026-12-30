"""Building blocks shared by every CRUD endpoint."""

from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import transaction
from django.db.models import ProtectedError
from rest_framework import serializers, status, viewsets
from rest_framework.exceptions import APIException
from rest_framework.permissions import SAFE_METHODS, BasePermission

from apps.accounts.models import RoleKind
from apps.audit.services import describe, diff, record, snapshot
from apps.tenancy.context import current_school, get_context
from apps.tenancy.models import TenantModel

ALL_ROLES = tuple(RoleKind)


class Conflict(APIException):
    status_code = status.HTTP_409_CONFLICT
    default_detail = "This row is still in use and cannot be deleted."
    default_code = "conflict"


class RolePermission(BasePermission):
    """Reads need a kind in `view.read_roles`, writes a kind in `view.write_roles`.

    The "kind" (admin / teacher / student / parent) comes from the caller's ACTIVE
    MEMBERSHIP, not from the user: the same person can be a teacher in one school and a
    parent in another. A user with no usable membership (for example a platform admin) has
    no kind, so every school endpoint answers 403 for them.

    This is the coarse check (which kind may call the endpoint at all). Which ROWS a
    user may touch is decided by the scoped queryset: a row outside it is a 404.
    """

    def has_permission(self, request, view):
        user = request.user
        if not (user and user.is_authenticated):
            return False
        roles = view.read_roles if request.method in SAFE_METHODS else view.write_roles
        return get_context(request).kind in roles

    def has_object_permission(self, request, view, obj):
        # Hook for "teacher may edit only rows of their own lessons" (later PRs).
        if request.method in SAFE_METHODS:
            return True
        return view.can_write_object(get_context(request), obj)


class SchoolScopedPrimaryKeyRelatedField(serializers.PrimaryKeyRelatedField):
    """A foreign-key field that only accepts rows of the caller's school.

    A plain PrimaryKeyRelatedField(queryset=Grade.objects.all()) would accept the id of ANY
    school's grade. Here `get_queryset()` narrows the declared queryset to the school of the
    request context, so an id from another school is "Invalid pk ... object does not exist":
    the same answer as for an id that was never used, which never reveals that it exists.
    DRF calls get_queryset() on every request (not once at import time), which is why the
    scoping can live here. For teachers and parents (global rows) "of the school" means
    "has an active membership there"; see `ScopedQuerySet.of_school`.
    """

    def get_queryset(self):
        queryset = super().get_queryset()
        request = self.context.get("request")
        if queryset is None or request is None:
            return queryset
        return queryset.of_school(get_context(request).school)


class ScopedModelViewSet(viewsets.ModelViewSet):
    """list / retrieve / create / update / partial_update / destroy, school- and role-scoped.

    Subclasses set `queryset` (with select_related/prefetch for the list shape),
    `serializer_class`, and optionally `read_roles` / `write_roles`.
    """

    permission_classes = [RolePermission]
    read_roles = ALL_ROLES
    write_roles = (RoleKind.ADMIN,)

    def get_queryset(self):
        qs = super().get_queryset()
        if getattr(self, "swagger_fake_view", False):  # drf-spectacular building the schema
            return qs.none()
        return qs.for_user(get_context(self.request))

    def can_write_object(self, ctx, obj):
        return True

    # Every write below also writes an audit row INSIDE the same transaction: if the audit
    # insert fails the change is rolled back, and if the change fails no audit row is left.
    # Because it lives here, every new endpoint built on this class is audited automatically.

    def perform_create(self, serializer):
        # `school` is never an API field: the server decides it. save(**kwargs) merges the
        # extra values into validated_data, so they reach the model before full_clean().
        model = serializer.Meta.model
        with transaction.atomic():
            if issubclass(model, TenantModel):
                serializer.save(school=current_school(self.request))
            else:
                serializer.save()  # teachers and parents are global (no school) in v1.1
            instance = serializer.instance
            school = get_context(self.request).school
            record(self.request, "create", target=instance, after=snapshot(instance, school))

    def perform_update(self, serializer):
        with transaction.atomic():
            school = get_context(self.request).school
            # serializer.instance was just read from the database and save() edits it in
            # place, so the "before" snapshot has to be taken first.
            before = snapshot(serializer.instance, school)
            serializer.save()
            changed_before, changed_after = diff(before, snapshot(serializer.instance, school))
            if "password" in serializer.validated_data:
                # Say THAT it changed, never the value (or even its hash).
                changed_after["credentials_changed"] = True
            if changed_before or changed_after:  # a save that changed nothing is not news
                record(
                    self.request, "update", target=serializer.instance,
                    before=changed_before, after=changed_after,
                )  # fmt: skip

    def perform_destroy(self, instance):
        with transaction.atomic():
            school = get_context(self.request).school
            # Capture before deleting: Django clears the instance's pk afterwards.
            target, before = describe(instance), snapshot(instance, school)
            after = self.destroy_instance(instance)
            record(self.request, "delete", target=target, before=before, after=after)

    def destroy_instance(self, instance) -> dict | None:
        """Remove `instance`. Return extra facts for the audit row's "after" (or None).

        Subclasses override this when "delete" does not remove the row (see PersonViewSet).
        """
        try:
            instance.delete()
        except ProtectedError as e:
            # on_delete=PROTECT fired: say what still points here instead of a 500.
            blockers = sorted({str(obj._meta.verbose_name_plural) for obj in e.protected_objects})
            raise Conflict(f"Cannot delete: it still has {', '.join(blockers)}.") from e
        return None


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
