"""Start the real app for the browser tests: built page, Django and an empty PostgreSQL database.

Playwright runs this. See playwright.config.ts.
"""

import os
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent.parent / "backend")]
os.environ["DJANGO_SETTINGS_MODULE"] = "e2e_settings"
os.environ["DEBUG"] = "true"

import django  # noqa: E402
import psycopg  # noqa: E402
from django.conf import settings  # noqa: E402
from django.core.management import call_command  # noqa: E402
from psycopg import sql  # noqa: E402


def new_database():
    database = settings.DATABASES["default"]
    assert database["NAME"].endswith("_e2e")
    name = sql.Identifier(database["NAME"])
    with psycopg.connect(
        dbname=database["NAME"].removesuffix("_e2e"),
        user=database["USER"],
        password=database["PASSWORD"],
        host=database["HOST"],
        port=database["PORT"],
        autocommit=True,
    ) as connection:
        connection.execute(sql.SQL("DROP DATABASE IF EXISTS {} WITH (FORCE)").format(name))
        connection.execute(sql.SQL("CREATE DATABASE {}").format(name))


def main():
    if not (settings.FRONTEND_BUILD / "index.html").exists():
        raise SystemExit("Run `npm run build` first.")
    shutil.rmtree(settings.FOLDER, ignore_errors=True)
    settings.FOLDER.mkdir()
    django.setup()
    new_database()
    call_command("migrate", verbosity=0)

    from accounts.models import User

    User.objects.create_superuser("admin@example.com", "only-for-browser-tests", name="Asha Admin")
    call_command("runserver", "127.0.0.1:8123", use_reloader=False)


if __name__ == "__main__":
    main()
