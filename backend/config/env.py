"""Small helpers for reading settings from environment variables."""

import os

from django.core.exceptions import ImproperlyConfigured


def required(name):
    value = os.environ.get(name, "").strip()
    if not value:
        raise ImproperlyConfigured(f"Set the {name} environment variable (see .env.example).")
    return value


def optional(name, default):
    return os.environ.get(name, "").strip() or default


def flag(name):
    """Return a true/false setting. Blank means false; anything unclear is an error."""
    value = os.environ.get(name, "").strip().lower()
    if value in {"", "false", "0", "no"}:
        return False
    if value in {"true", "1", "yes"}:
        return True
    raise ImproperlyConfigured(f"{name} must be true or false.")


def csv(name):
    return [item.strip() for item in os.environ.get(name, "").split(",") if item.strip()]
