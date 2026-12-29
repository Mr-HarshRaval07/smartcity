"""The normal settings, with a separate database, photo folder and mailbox for browser tests."""

from pathlib import Path

from config.settings import *  # noqa: F403
from config.settings import DATABASES, LOGGING

FOLDER = Path(__file__).resolve().parent.parent / ".e2e"
DATABASES["default"]["NAME"] += "_e2e"
MEDIA_ROOT = FOLDER / "media"
EMAIL_BACKEND = "django.core.mail.backends.filebased.EmailBackend"
EMAIL_FILE_PATH = FOLDER / "mail"
FRONTEND_BUILD = WHITENOISE_ROOT = FOLDER.parent / "dist"
FRONTEND_URL = "http://localhost:8123"

# The tests read this file to check what a server log contains.
LOGGING["handlers"]["file"] = {
    "class": "logging.FileHandler",
    "filename": FOLDER / "server.log",
    "encoding": "utf-8",
    "delay": True,
}
LOGGING["root"]["handlers"].append("file")
LOGGING["loggers"] = {"django.server": {"handlers": ["file"], "level": "INFO"}}
