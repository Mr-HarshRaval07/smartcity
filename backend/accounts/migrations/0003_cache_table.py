from django.core.management import call_command
from django.db import migrations


def create(apps, schema_editor):
    call_command("createcachetable", database=schema_editor.connection.alias, verbosity=0)


class Migration(migrations.Migration):
    """Create the cache table behind the sign-up and reset limits, so setup needs only `migrate`."""

    dependencies = [("accounts", "0002_roles_and_departments")]

    operations = [migrations.RunPython(create, migrations.RunPython.noop)]
