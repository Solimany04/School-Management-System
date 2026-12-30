"""What a permission request can ask for: a small registry of action types.

Adding a type = write one `Action` subclass and call `register()` on it. Nothing else changes:
the API validates, lists and runs actions through this registry.

    class SomethingNew(Action):
        code = "something_new"
        label = "Do something new"
        def validate_target(self, school, target): ...
        def execute(self, perm_request, actor): ...
    register(SomethingNew())
"""

import secrets
from dataclasses import dataclass, field
from typing import Any

from django.db import transaction
from rest_framework.exceptions import ValidationError

from apps.accounts.models import User
from apps.audit.services import Target

from .models import Membership


@dataclass(frozen=True)
class AuditEntry:
    """One extra audit row an action wants written when it runs.

    `target` is a model instance or an `apps.audit.services.Target`; `after` must hold no secret.
    """

    action: str  # e.g. "user.password_reset"
    target: Any
    after: dict = field(default_factory=dict)


@dataclass(frozen=True)
class ActionResult:
    """What `Action.execute` hands back; the view stores/records/returns it generically."""

    public: dict  # stored on the request: safe to show to the school
    secret: str | None = None  # shown ONCE to the platform admin; never stored or logged
    audit: tuple[AuditEntry, ...] = ()  # extra rows, filed under the request's school


class Action:
    """One kind of permission request."""

    code: str = ""  # stored in PermissionRequest.action_type
    label: str = ""  # shown in the UI

    def validate_target(self, school, target):
        """Check `target` for a request filed by `school`; return the cleaned target.

        Raise `rest_framework.exceptions.ValidationError` (a 400) when it is not acceptable.
        It runs again at execution time, because the world may have changed since filing.
        """
        raise NotImplementedError

    def execute(self, perm_request, actor):
        """Carry the request out and return an `ActionResult`.

        `public` is stored on the request (it must be safe to show to the school). `secret` is
        shown ONCE to `actor` in the execute response and is never stored or logged; use None
        when there is nothing to hand over. `audit` lists any extra audit rows (for example one
        on the person it happened to); the view writes them, so it knows nothing of the action.
        """
        raise NotImplementedError


_REGISTRY: dict[str, Action] = {}


def register(action: Action) -> Action:
    _REGISTRY[action.code] = action
    return action


def get_action(code: str) -> Action | None:
    return _REGISTRY.get(code)


def all_actions() -> list[Action]:
    return list(_REGISTRY.values())


class ResetPassword(Action):
    """Reset the password of a user who belongs to more than one school.

    A manager may not do this alone, because the same login also opens other schools. (A user
    of one school only needs no platform request; v1.1 only explains that.)
    """

    code = "reset_password"
    label = "Reset the password of a user who belongs to more than one school"

    # One message for "no such id", "belongs to another school" and "platform admin", so the
    # answer never reveals that a user exists elsewhere.
    NOT_FOUND = "No such user in your school."
    ONLY_HERE = "This user belongs only to your school, so no platform request is needed."

    def validate_target(self, school, target):
        user_id = target.get("userId") if isinstance(target, dict) else None
        # bool is a subclass of int in Python, so exclude it explicitly.
        if (
            not isinstance(target, dict)
            or set(target) != {"userId"}
            or not isinstance(user_id, int)
            or isinstance(user_id, bool)
        ):
            raise ValidationError({"target": ['Use {"userId": <number>}.']})
        member_of = Membership.objects.filter(user_id=user_id, is_active=True)
        user = User.objects.filter(pk=user_id, is_platform_admin=False).first()
        if user is None or not member_of.filter(school=school).exists():
            raise ValidationError({"target": [self.NOT_FOUND]})
        if not member_of.exclude(school=school).exists():
            raise ValidationError({"target": [self.ONLY_HERE]})
        return {"userId": user_id}

    def execute(self, perm_request, actor):
        target = self.validate_target(perm_request.school, perm_request.target)  # still true?
        with transaction.atomic():
            user = User.objects.select_for_update().get(pk=target["userId"])
            # ~12 URL-safe characters: strong, and easy enough to read out over the phone.
            temporary = secrets.token_urlsafe(9)
            user.set_password(temporary)  # stores only the hash
            # v1.2 adds "must change password at next login"; until then it is just a new password.
            user.save(update_fields=["password", "updated_at"])
        # A second audit row on the person it happened to, so their own history shows it. A user
        # has no school of their own, so say which school's history the row belongs to.
        who = Target(
            type=user._meta.label_lower,
            id=str(user.pk),
            label=str(user)[:255],
            school_id=perm_request.school_id,
        )
        return ActionResult(
            public={"userId": user.pk},
            secret=temporary,
            audit=(AuditEntry("user.password_reset", who, {"temporary": True}),),
        )


register(ResetPassword())
