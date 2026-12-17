from django.db import models


class ScopedQuerySet(models.QuerySet):
    """A QuerySet that knows which rows a given request context may see.

    Every API view reads through `Model.objects.for_user(ctx)` (see
    `apps.core.api.ScopedModelViewSet`), so scoping lives in ONE method per model. `ctx` is
    the `RequestContext` (user + active membership). The rule is always two steps:
    1. the school: only rows of the context's school (`in_school`), then
    2. the reach: of those, only what the role may see (the kind: admin / teacher / ...).
    """

    def for_user(self, ctx):
        # Secure default: a model that forgets to override this shows nothing.
        return self.none()

    def of_school(self, school):
        """Rows belonging to `school` (nothing when there is no school). No role logic."""
        if school is None:
            return self.none()
        return self.filter(school=school)

    def in_school(self, ctx):
        """Step 1 of `for_user`: the context's school, or nothing at all.

        A context with no school (no membership), or whose role has a reach that is not
        implemented yet (stage / grade / class: v1.2), gets no rows.
        """
        if ctx.school is None or ctx.kind is None:
            return self.none()
        return self.of_school(ctx.school)
