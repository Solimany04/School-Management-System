from django.db import models


class ScopedQuerySet(models.QuerySet):
    """A QuerySet that knows which rows a given user may see.

    Every API view reads through `Model.objects.for_user(request.user)` (see
    `apps.core.api.ScopedModelViewSet`), so role scoping lives in ONE method per model.
    When multi-tenancy arrives (ADR-013), the `school` filter is added here too.
    """

    def for_user(self, user):
        # Secure default: a model that forgets to override this shows nothing.
        return self.none()
