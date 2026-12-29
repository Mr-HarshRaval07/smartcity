# Runs inside the container. Stops if the database cannot be updated.
set -e
python manage.py migrate --noinput
exec gunicorn config.wsgi --bind "0.0.0.0:${PORT:-8000}" --workers 2 --timeout 60 --access-logfile -
