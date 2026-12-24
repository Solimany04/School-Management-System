from django.contrib.auth import authenticate, login, logout
from django.utils.decorators import method_decorator
from django.views.decorators.csrf import csrf_protect, ensure_csrf_cookie
from drf_spectacular.utils import OpenApiResponse, extend_schema, inline_serializer
from rest_framework import serializers, status
from rest_framework.authentication import SessionAuthentication
from rest_framework.exceptions import AuthenticationFailed
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView
from rest_framework_simplejwt.exceptions import InvalidToken, TokenError
from rest_framework_simplejwt.views import TokenObtainPairView

from apps.audit.services import record
from apps.tenancy.context import activate_membership, get_context, valid_memberships

from .serializers import (
    ActAsSerializer,
    LoginSerializer,
    RoleTokenObtainPairSerializer,
    UserSerializer,
)

Detail = inline_serializer("Detail", {"detail": serializers.CharField()})


@method_decorator(ensure_csrf_cookie, name="dispatch")  # makes Django set the csrftoken cookie
class CsrfView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []

    @extend_schema(responses={204: None}, summary="Set the csrftoken cookie")
    def get(self, request):
        return Response(status=status.HTTP_204_NO_CONTENT)


# DRF's SessionAuthentication only checks CSRF for already-logged-in users, so an anonymous
# login POST would skip it. csrf_protect forces the check (login CSRF is a real attack).
@method_decorator(csrf_protect, name="dispatch")
class LoginView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []  # login must work even if the browser holds a stale session
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "login"  # rate comes from REST_FRAMEWORK["DEFAULT_THROTTLE_RATES"]["login"]

    @extend_schema(
        request=LoginSerializer,
        responses={200: UserSerializer, 400: Detail, 429: OpenApiResponse(description="Throttled")},
        summary="Log in with username and password (session cookie)",
    )
    def post(self, request):
        data = LoginSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        user = authenticate(request, **data.validated_data)
        if user is None:  # same message for unknown user / wrong password: don't leak which
            # Who tried is the username they typed (never the password). No actor: nobody
            # is logged in. The throttle above limits how fast these rows can pile up.
            record(request, "auth.login_failed", actor_label=data.validated_data["username"])
            return Response(
                {"detail": "Invalid username or password."}, status=status.HTTP_400_BAD_REQUEST
            )
        login(request, user)  # creates the session and rotates the CSRF token
        # get_context picks the user's first valid membership and stores it in the session.
        get_context(request)
        record(request, "auth.login")  # school/membership come from the context just built
        return Response(UserSerializer(user, context={"request": request}).data)


class LogoutView(APIView):
    @extend_schema(request=None, responses={204: None}, summary="Log out (ends the session)")
    def post(self, request):
        record(request, "auth.logout")  # before logout(): afterwards nobody is logged in
        logout(request)
        return Response(status=status.HTTP_204_NO_CONTENT)


class MeView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(responses=UserSerializer, summary="The current user")
    def get(self, request):
        return Response(UserSerializer(request.user, context={"request": request}).data)


class ActAsView(APIView):
    """Switch the active school for this browser session."""

    permission_classes = [IsAuthenticated]
    # Sessions only: a JWT's school is fixed in the token (get a new token to switch).
    # SessionAuthentication also enforces CSRF on this POST, like every other session write.
    authentication_classes = [SessionAuthentication]

    @extend_schema(
        request=ActAsSerializer,
        responses={200: UserSerializer, 400: Detail},
        summary="Act as another of your memberships (switch school)",
    )
    def post(self, request):
        data = ActAsSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        wanted = data.validated_data["membershipId"]
        membership = next((m for m in valid_memberships(request.user) if m.pk == wanted), None)
        if membership is None:  # not yours / ended / suspended / unknown: one generic answer
            return Response(
                {"detail": "That membership is not available."}, status=status.HTTP_400_BAD_REQUEST
            )
        old = get_context(request).membership
        activate_membership(request, membership)
        # The context now holds the NEW membership, so the row is filed under the new school.
        record(
            request, "auth.act_as",
            before={"membership_id": old.pk if old else None},
            after={"membership_id": membership.pk},
        )  # fmt: skip
        return Response(UserSerializer(request.user, context={"request": request}).data)


class RoleTokenObtainPairView(TokenObtainPairView):
    serializer_class = RoleTokenObtainPairSerializer

    def post(self, request, *args, **kwargs):
        # Same flow as simplejwt's TokenViewBase.post, plus the audit row.
        serializer = self.get_serializer(data=request.data)
        try:
            serializer.is_valid(raise_exception=True)
        except AuthenticationFailed:
            sent = request.data.get("username", "") if hasattr(request.data, "get") else ""
            record(request, "auth.login_failed", actor_label=str(sent))
            raise
        except TokenError as e:
            raise InvalidToken(e.args[0]) from e
        record(request, "auth.token", actor=serializer.user, membership=serializer.membership)
        return Response(serializer.validated_data, status=status.HTTP_200_OK)
