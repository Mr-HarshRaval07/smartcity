"""Django settings. Anything secret or machine-specific comes from the environment."""

from pathlib import Path

from dotenv import load_dotenv

from config import env

BASE_DIR = Path(__file__).resolve().parent.parent

# Real environment variables win over values in .env.
load_dotenv(BASE_DIR.parent / ".env")

SECRET_KEY = env.required("SECRET_KEY")
DEBUG = env.flag("DEBUG")
ALLOWED_HOSTS = env.csv("ALLOWED_HOSTS")
if not DEBUG:
    env.required("ALLOWED_HOSTS")

INSTALLED_APPS = [
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "rest_framework",
    "accounts",
    "complaints",
    "predictions",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "config.upload_limit.upload_limit",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"

DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": env.required("DB_NAME"),
        "USER": env.required("DB_USER"),
        "PASSWORD": env.required("DB_PASSWORD"),
        "HOST": env.optional("DB_HOST", "localhost"),
        "PORT": env.optional("DB_PORT", "5432"),
        "OPTIONS": {
            "connect_timeout": 5,
            # "prefer" is the PostgreSQL default. Use "require" or "verify-full" over a network.
            "sslmode": env.optional("DB_SSLMODE", "prefer"),
        },
    }
}
# Sign-up and reset limits live in the database so every server process shares them.
CACHES = {
    "default": {
        "BACKEND": "django.core.cache.backends.db.DatabaseCache",
        "LOCATION": "django_cache",
        # The default of 300 would forget some visitors' limits early.
        "OPTIONS": {"MAX_ENTRIES": 20_000},
    }
}
# Uploaded photos. This folder has no public address: views check permission first.
MEDIA_ROOT = BASE_DIR.parent / "media"
# In production the photos go to a private bucket, because containers lose their disk.
if not DEBUG:
    STORAGES = {
        "default": {
            "BACKEND": "storages.backends.s3.S3Storage",
            "OPTIONS": {
                "bucket_name": env.required("PHOTO_BUCKET"),
                "endpoint_url": env.optional("PHOTO_ENDPOINT", None),
                "region_name": env.optional("PHOTO_REGION", None),
                "access_key": env.required("PHOTO_ACCESS_KEY"),
                "secret_key": env.required("PHOTO_SECRET_KEY"),
            },
        },
        "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
    }

# The built React app. Set by the Docker image; blank in development, where Vite serves it.
FRONTEND_BUILD = (
    Path(env.optional("FRONTEND_BUILD", "")) if env.optional("FRONTEND_BUILD", "") else None
)
WHITENOISE_ROOT = FRONTEND_BUILD

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

AUTH_USER_MODEL = "accounts.User"
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": f"django.contrib.auth.password_validation.{name}"}
    for name in (
        "UserAttributeSimilarityValidator",
        "MinimumLengthValidator",
        "CommonPasswordValidator",
        "NumericPasswordValidator",
    )
]

# How many proxies in front of the app are trusted. Zero trusts none. Each must add the address
# it saw to X-Forwarded-For, and visitors must not be able to reach the app around them.
TRUSTED_PROXIES = int(env.optional("TRUSTED_PROXIES", "0"))

# Private by default: a view must opt in to being public.
REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": ["rest_framework.authentication.SessionAuthentication"],
    "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.IsAuthenticated"],
    "DEFAULT_RENDERER_CLASSES": ["rest_framework.renderers.JSONRenderer"],
    "DEFAULT_THROTTLE_RATES": {
        "register": "10/hour",
        "password-reset": "10/hour",
        "report": "30/hour",
    },
    # How many proxies in front of the app may report the visitor's address. Zero trusts none.
    "NUM_PROXIES": TRUSTED_PROXIES,
}

# Emails are printed in the terminal in development and sent by SMTP otherwise.
if DEBUG:
    EMAIL_BACKEND = "django.core.mail.backends.console.EmailBackend"
    FRONTEND_URL = env.optional("FRONTEND_URL", "http://localhost:5173").rstrip("/")
else:
    FRONTEND_URL = env.required("FRONTEND_URL").rstrip("/")
    EMAIL_HOST = env.required("EMAIL_HOST")
    EMAIL_PORT = int(env.optional("EMAIL_PORT", "587"))
    EMAIL_HOST_USER = env.required("EMAIL_HOST_USER")
    EMAIL_HOST_PASSWORD = env.required("EMAIL_HOST_PASSWORD")
    EMAIL_USE_TLS = True
    EMAIL_TIMEOUT = 10
    DEFAULT_FROM_EMAIL = env.required("DEFAULT_FROM_EMAIL")
PASSWORD_RESET_TIMEOUT = 60 * 60 * 24

# Map tiles are refused without a site address. Only the origin is sent, never the page path,
# not even to this app, so page addresses do not end up in its log.
SECURE_REFERRER_POLICY = "strict-origin"
SESSION_COOKIE_SECURE = not DEBUG
CSRF_COOKIE_SECURE = not DEBUG
SECURE_SSL_REDIRECT = not DEBUG
# Hosts check health from inside their network, without HTTPS.
SECURE_REDIRECT_EXEMPT = [r"^api/health/$"]
SECURE_HSTS_SECONDS = 0 if DEBUG else 60 * 60 * 24 * 30
SECURE_HSTS_INCLUDE_SUBDOMAINS = not DEBUG
# Preloading is a permanent promise for a whole domain, so it is left off on purpose.
SILENCED_SYSTEM_CHECKS = ["security.W021"]
if TRUSTED_PROXIES:
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")

# Errors go to the host's log. Without this, Django hides them in production.
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "handlers": {"console": {"class": "logging.StreamHandler"}},
    "root": {"handlers": ["console"], "level": "INFO"},
}

# Times are stored in UTC and shown in India time.
LANGUAGE_CODE = "en-us"
TIME_ZONE = "Asia/Kolkata"
USE_TZ = True
