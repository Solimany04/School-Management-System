"""Which school is this request about?

Until per-request school resolution arrives (a later PR), there is one school and this
returns it. Every code path asks here, so the real rule only has to be written once.
"""

from rest_framework import status
from rest_framework.exceptions import APIException

from .models import School


class NoSchool(APIException):
    status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    default_detail = "No school is set up."
    default_code = "no_school"


def current_school(request) -> School:
    school = School.objects.order_by("id").first()
    if school is None:
        raise NoSchool()
    return school
