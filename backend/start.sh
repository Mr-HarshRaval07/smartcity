# Runs inside the container. Stops if the database cannot be updated.
set -e
python manage.py migrate --noinput
# Picks up complaints that a crash or failure left waiting. A problem here must not stop the app.
python manage.py fill_queues || echo "The assignment queues were not filled."
exec gunicorn config.wsgi --bind "0.0.0.0:${PORT:-8000}" --workers 2 --timeout 60 --access-logfile -
