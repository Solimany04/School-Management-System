"""Middleware shared by every app."""

import re
import uuid

# A caller-supplied id is only kept when it is short and plain: it ends up in logs, the audit
# table and a response header, so anything exotic (spaces, newlines, huge strings) is dropped.
_SANE_ID = re.compile(r"[A-Za-z0-9-]{1,64}")


class RequestIdMiddleware:
    """Give every request an id: `request.request_id`, echoed in the `X-Request-ID` header.

    A reverse proxy or API client may send its own `X-Request-ID`, so one id can follow a
    request across systems. Otherwise a new random one is made. The audit log stores it, so a
    log row can be matched to the response a user reported.
    """

    def __init__(self, get_response):
        # Django builds the middleware once and calls the instance for every request.
        self.get_response = get_response

    def __call__(self, request):
        incoming = request.headers.get("X-Request-ID", "")
        request.request_id = incoming if _SANE_ID.fullmatch(incoming) else uuid.uuid4().hex
        response = self.get_response(request)
        response["X-Request-ID"] = request.request_id
        return response
