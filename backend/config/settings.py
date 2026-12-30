"""Django settings. Configuration comes from environment variables (12-factor style)."""

from datetime import timedelta
from pathlib import Path

import environ

from config import __version__

BASE_DIR = Path(__file__).resolve().parent.parent  # the backend/ folder

# django-environ: `env("NAME", default=...)` reads an environment variable and
# casts it to the right type. Missing variable and no default = clear error.
env = environ.Env(DEBUG=(bool, False))
# Optional local .env file (backend/.env). Real environment variables win.
environ.Env.read_env(BASE_DIR / ".env")

# DEBUG shows detailed error pages. NEVER True in production, so it defaults to False.
DEBUG = env("DEBUG")

# SECRET_KEY signs cookies and tokens. Required in production; in DEBUG a throwaway is allowed.
SECRET_KEY = env("SECRET_KEY", default="dev-insecure-change-me" if DEBUG else environ.Env.NOTSET)

# Hosts Django will answer to, and origins allowed to send CSRF-protected POSTs.
ALLOWED_HOSTS = env.list("ALLOWED_HOSTS", default=[])
CSRF_TRUSTED_ORIGINS = env.list("CSRF_TRUSTED_ORIGINS", default=[])

# On Vercel, system variables name the deployment's own domains (no https:// prefix):
# VERCEL_URL (this deployment), VERCEL_BRANCH_URL (this branch), VERCEL_PROJECT_PRODUCTION_URL
# (shortest production domain). Trust them so production and preview deployments work without
# editing env vars. A custom domain still goes in ALLOWED_HOSTS / CSRF_TRUSTED_ORIGINS.
for _name in ("VERCEL_URL", "VERCEL_BRANCH_URL", "VERCEL_PROJECT_PRODUCTION_URL"):
    _host = env.str(_name, default="")
    if _host:
        ALLOWED_HOSTS.append(_host)
        CSRF_TRUSTED_ORIGINS.append(f"https://{_host}")

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    # Third party
    "rest_framework",  # Django REST Framework: API views, serializers
    "django_filters",  # ?field=value filtering for list endpoints
    "drf_spectacular",  # generates the OpenAPI schema + Swagger UI
    "rest_framework_simplejwt",  # JWT login for services
    "rest_framework_simplejwt.token_blacklist",  # DB table of revoked refresh tokens
    # Our apps
    "apps.core",
    "apps.accounts",
    "apps.tenancy",
    "apps.audit",
    "apps.academics",
    "apps.people",
    "apps.communication",
    "apps.demo",  # seed_demo management command only (no models)
]

# Middleware = functions wrapping every request/response, run in this order.
MIDDLEWARE = [
    "apps.core.middleware.RequestIdMiddleware",  # first, so every response carries X-Request-ID
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",  # static files; keep right after Security
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",  # also does APPEND_SLASH (/x -> /x/)
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"  # the module holding the top-level URL routes

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"
# ASGI_APPLICATION is deliberately NOT set: Vercel prefers ASGI when both are set, and this
# project is plain sync Django. Vercel's entrypoint is pinned in the root vercel.json.

# DATABASE_URL like postgres://user:pass@host:5432/dbname is parsed into Django's dict.
DATABASES = {
    "default": env.db("DATABASE_URL", default="postgres://school:school@localhost:5432/school"),
}
# Serverless + a connection pooler (Neon's PgBouncer, transaction mode). Set DB_POOLER=True there.
#  - CONN_MAX_AGE=0: close the connection after each request (a function instance must not
#    hold connections open; the pooler multiplexes them).
#  - DISABLE_SERVER_SIDE_CURSORS: transaction pooling breaks server-side cursors (Django docs,
#    "Transaction pooling and server-side cursors").
#  - prepare_threshold=None: stop psycopg from using server-side prepared statements, which
#    do not survive switching backend connections between transactions.
# Local dev, tests and the unpooled URL used for migrations leave DB_POOLER unset.
DATABASES["default"]["CONN_MAX_AGE"] = env.int("CONN_MAX_AGE", default=0)
if env.bool("DB_POOLER", default=False):
    DATABASES["default"]["DISABLE_SERVER_SIDE_CURSORS"] = True
    DATABASES["default"].setdefault("OPTIONS", {})["prepare_threshold"] = None
# Neon's connection strings already carry ?sslmode=require; this forces it for any other URL.
if env("DB_SSLMODE", default=""):
    DATABASES["default"].setdefault("OPTIONS", {})["sslmode"] = env("DB_SSLMODE")

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# --- Authentication ---------------------------------------------------------
# Our own User model (role field). Must be set before the first `migrate`; changing
# it later is painful.
AUTH_USER_MODEL = "accounts.User"
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

# --- Internationalisation ---------------------------------------------------
LANGUAGE_CODE = "en-us"
TIME_ZONE = "UTC"
USE_TZ = True  # store timezone-aware datetimes (always UTC in the DB)

# --- Static files -----------------------------------------------------------
# In production only /api/* is routed to Django (everything else goes to
# Next.js), so static files (admin CSS, Swagger UI) must also live under /api/.
STATIC_URL = "/api/static/"
STATIC_ROOT = BASE_DIR / "staticfiles"  # `collectstatic` copies files here; WhiteNoise serves them
STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {
        # Hashed file names + gzip/brotli. The manifest only exists after `collectstatic`, so
        # dev and tests use the plain storage.
        "BACKEND": (
            "django.contrib.staticfiles.storage.StaticFilesStorage"
            if DEBUG
            else "whitenoise.storage.CompressedManifestStaticFilesStorage"
        )
    },
}

# --- Logging ----------------------------------------------------------------
# Serverless has no log files: write to stdout/stderr and Vercel shows it in function logs.
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {"plain": {"format": "%(levelname)s %(name)s: %(message)s"}},
    "handlers": {"console": {"class": "logging.StreamHandler", "formatter": "plain"}},
    "root": {"handlers": ["console"], "level": env("LOG_LEVEL", default="INFO")},
}

# --- Cookies / security -----------------------------------------------------
# A school-day session: the cookie expires 8 hours after login (Django's default is 2 weeks).
# A shared classroom computer should not stay logged in for days.
SESSION_COOKIE_AGE = env.int("SESSION_COOKIE_AGE", default=8 * 60 * 60)
SESSION_COOKIE_HTTPONLY = True  # JavaScript cannot read the session cookie
SESSION_COOKIE_SAMESITE = "Lax"  # not sent on cross-site POSTs
CSRF_COOKIE_SAMESITE = "Lax"
SESSION_COOKIE_SECURE = not DEBUG  # HTTPS only outside local dev
CSRF_COOKIE_SECURE = not DEBUG
if not DEBUG:
    # Vercel terminates HTTPS and tells us via this header; trust it.
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
    SECURE_SSL_REDIRECT = env.bool("SECURE_SSL_REDIRECT", default=True)
    SECURE_HSTS_SECONDS = env.int("SECURE_HSTS_SECONDS", default=3600)
    SECURE_HSTS_INCLUDE_SUBDOMAINS = True
    SECURE_HSTS_PRELOAD = False  # opt in deliberately once the domain is final
    # `check --deploy` warns about the line above. Preloading needs a domain we own (not
    # *.vercel.app), so the warning is expected; silenced so CI can fail on every other warning.
    SILENCED_SYSTEM_CHECKS = ["security.W021"]

# --- Audit log --------------------------------------------------------------
# The audit log stores the caller's IP. Behind Vercel the TCP peer (REMOTE_ADDR) is Vercel's
# proxy, and the real client is the FIRST entry of X-Forwarded-For (Vercel overwrites the
# header, so a client cannot forge it). Anyone who can reach Django directly CAN forge it, so
# it is trusted only outside DEBUG, the same assumption as SECURE_PROXY_SSL_HEADER above.
TRUST_X_FORWARDED_FOR = env.bool("TRUST_X_FORWARDED_FOR", default=not DEBUG)

# --- Django REST Framework --------------------------------------------------
REST_FRAMEWORK = {
    # Tried in order: browser session cookie first, then `Authorization: Bearer <jwt>`.
    "DEFAULT_AUTHENTICATION_CLASSES": [
        "rest_framework.authentication.SessionAuthentication",
        "rest_framework_simplejwt.authentication.JWTAuthentication",
    ],
    # Rates per throttle scope, overridable from the environment (e.g. LOGIN_THROTTLE_RATE=5/min).
    "DEFAULT_THROTTLE_RATES": {"login": env("LOGIN_THROTTLE_RATE", default="10/min")},
    # Secure by default: every endpoint needs login unless it opts out (e.g. health).
    "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.IsAuthenticated"],
    "DEFAULT_FILTER_BACKENDS": [
        "django_filters.rest_framework.DjangoFilterBackend",  # ?field=value
        "rest_framework.filters.SearchFilter",  # ?search=text
        "rest_framework.filters.OrderingFilter",  # ?ordering=name
    ],
    "DEFAULT_PAGINATION_CLASS": "apps.core.pagination.StandardPagination",  # page + page_size
    "DEFAULT_SCHEMA_CLASS": "drf_spectacular.openapi.AutoSchema",
    # JSON only in production. DRF's browsable HTML API is a dev convenience; Swagger at
    # /api/docs/ is the public documentation.
    "DEFAULT_RENDERER_CLASSES": (
        ["rest_framework.renderers.JSONRenderer", "rest_framework.renderers.BrowsableAPIRenderer"]
        if DEBUG
        else ["rest_framework.renderers.JSONRenderer"]
    ),
}

SIMPLE_JWT = {
    "ACCESS_TOKEN_LIFETIME": timedelta(minutes=10),  # short: a stolen access token expires fast
    "REFRESH_TOKEN_LIFETIME": timedelta(days=1),
    "ROTATE_REFRESH_TOKENS": True,  # every refresh returns a NEW refresh token...
    "BLACKLIST_AFTER_ROTATION": True,  # ...and the old one is revoked
    "UPDATE_LAST_LOGIN": False,  # skip a DB write on every token request
}

SPECTACULAR_SETTINGS = {
    "TITLE": "School Management System API",
    "DESCRIPTION": "REST API for the School Management System.",
    "VERSION": __version__,
    "SERVE_INCLUDE_SCHEMA": False,  # don't list the schema endpoint inside itself
    # Document both auth schemes: the session cookie and the JWT bearer header.
    # School.Status and PermissionRequest.Status are both called "status"; give them clear names.
    # Weekday is used by two differently named fields (day, workingDays).
    "ENUM_NAME_OVERRIDES": {
        "WeekdayEnum": "apps.core.models.Weekday",
        "SchoolStatusEnum": "apps.tenancy.models.School.Status",
        "PermissionRequestStatusEnum": "apps.tenancy.models.PermissionRequest.Status",
    },
    "SECURITY": [{"cookieAuth": []}, {"jwtAuth": []}],
    "APPEND_COMPONENTS": {
        "securitySchemes": {
            "cookieAuth": {"type": "apiKey", "in": "cookie", "name": "sessionid"},
            "jwtAuth": {"type": "http", "scheme": "bearer", "bearerFormat": "JWT"},
        }
    },
}
