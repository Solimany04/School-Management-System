"""The request context: who is calling, and as WHICH membership?

Authentication (DRF's SessionAuthentication / JWTAuthentication) only answers "which User".
A user can belong to several schools, so every request also needs an ACTIVE MEMBERSHIP: it
says which school the request is about and which role the person has there. Both together
(user + membership) form a `RequestContext`; querysets filter by its school first, then by the
role's reach (see `ScopedQuerySet.for_user`).

Where the active membership id is stored between requests:
- browser (session cookie): in the session, `request.session["membership_id"]`;
- services (JWT): in the token's `membership_id` claim.

The stored id is only a hint. It is re-validated on EVERY request (still the user's own,
still active, school not suspended), so ending a membership takes effect immediately even if
the browser or token still remembers it.
"""

from dataclasses import dataclass

from rest_framework import status
from rest_framework.exceptions import APIException
from rest_framework_simplejwt.tokens import Token

from apps.accounts.models import RoleKind

from .models import Membership, Role, School

SESSION_KEY = "membership_id"
_CACHE_ATTR = "_tenant_ctx"


class NoSchool(APIException):
    status_code = status.HTTP_403_FORBIDDEN
    default_detail = "No active school membership."
    default_code = "no_school"


def kind_for(portal: str, reach: str) -> str | None:
    """Map a role's (portal, reach) to the API "kind" the permission matrix understands.

    Reach levels without a kind (stage, grade, class) return None for now: such a person
    can log in but sees no rows until v1.2 adds MembershipScope.
    """
    if portal == Role.Portal.GUARDIAN:
        return RoleKind.PARENT
    if portal == Role.Portal.STUDENT:
        return RoleKind.STUDENT
    if portal == Role.Portal.STAFF:
        if reach == Role.Reach.SCHOOL:
            return RoleKind.ADMIN
        if reach == Role.Reach.OWN_SECTIONS:
            return RoleKind.TEACHER
    return None


# frozen=True: a context is a fact about one request and must not change under our feet.
@dataclass(frozen=True)
class RequestContext:
    user: object  # the User (or AnonymousUser)
    membership: Membership | None = None
    # Every valid membership of the user (used by /me); filled once, so no second query.
    memberships: tuple = ()

    @property
    def school(self) -> School | None:
        return self.membership.school if self.membership else None

    @property
    def role(self) -> Role | None:
        return self.membership.role if self.membership else None

    @property
    def kind(self) -> str | None:
        role = self.role
        return kind_for(role.portal, role.reach) if role else None

    @property
    def is_platform_admin(self) -> bool:
        return bool(getattr(self.user, "is_platform_admin", False))


def valid_memberships(user) -> list[Membership]:
    """The user's memberships that may be used right now, oldest first (one query).

    Valid = the membership is active and its school is not suspended.
    """
    if not (user and user.is_authenticated):
        return []
    return list(
        Membership.objects.filter(user=user, is_active=True)
        .exclude(school__status=School.Status.SUSPENDED)
        .select_related("school", "role")
        .order_by("id")
    )


def _stored_membership_id(request):
    # request.auth is the validated token when the request came in with a JWT, else None.
    auth = getattr(request, "auth", None)
    if isinstance(auth, Token):
        return auth.get("membership_id")
    session = getattr(request, "session", None)
    return session.get(SESSION_KEY) if session is not None else None


def get_context(request) -> RequestContext:
    """Build (once per request) the context for `request`."""
    cached = getattr(request, _CACHE_ATTR, None)
    if cached is not None:
        return cached
    user = getattr(request, "user", None)
    valid = valid_memberships(user)
    stored = _stored_membership_id(request)
    chosen = next((m for m in valid if m.pk == stored), None) or (valid[0] if valid else None)
    # Remember a first/changed choice for browsers, so the next request starts where this ended.
    session = getattr(request, "session", None)
    if session is not None and not isinstance(getattr(request, "auth", None), Token):
        if chosen is not None and chosen.pk != stored:
            session[SESSION_KEY] = chosen.pk
        elif chosen is None and stored is not None:
            session.pop(SESSION_KEY, None)
    ctx = RequestContext(user=user, membership=chosen, memberships=tuple(valid))
    # Setting an attribute on the request object is the usual way to cache per request.
    setattr(request, _CACHE_ATTR, ctx)
    return ctx


def activate_membership(request, membership: Membership) -> RequestContext:
    """Switch the session's active membership ("act as") and rebuild the context."""
    request.session[SESSION_KEY] = membership.pk
    if hasattr(request, _CACHE_ATTR):
        delattr(request, _CACHE_ATTR)
    return get_context(request)


def current_school(request) -> School:
    """The school this request is about, or a 403 when the caller has none."""
    school = get_context(request).school
    if school is None:
        raise NoSchool()
    return school
