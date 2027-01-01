#!/bin/sh
set -eu
case "$1" in
  api)
    exec gunicorn fpl.wsgi:application --bind 0.0.0.0:8000 --workers 1 --threads 4 --timeout 180
    ;;
  init)
    python manage.py migrate --noinput
    exec python manage.py bootstrap_fpl
    ;;
  scheduler)
    exec python manage.py run_scheduler
    ;;
  *) exec "$@" ;;
esac
