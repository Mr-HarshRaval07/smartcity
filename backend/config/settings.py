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
        "OPTIONS": {"connect_timeout": 5},
    }
}
# Sign-up and reset limits live in the database so every server process shares them.
CACHES = {
    "default": {
        "BACKEND": "django.core.cache.backends.db.DatabaseCache",
        "LOCATION": "django_cache",
    }
}
# Uploaded photos. This folder has no public address: views check permission first.
MEDIA_ROOT = BASE_DIR.parent / "media"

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
    "NUM_PROXIES": int(env.optional("TRUSTED_PROXIES", "0")),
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

# Map tiles are refused without a site address. Only the origin is sent, never the page path.
SECURE_REFERRER_POLICY = "strict-origin-when-cross-origin"
SESSION_COOKIE_SECURE = not DEBUG
CSRF_COOKIE_SECURE = not DEBUG

# Times are stored in UTC and shown in India time.
LANGUAGE_CODE = "en-us"
TIME_ZONE = "Asia/Kolkata"
USE_TZ = True
