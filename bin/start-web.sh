#!/bin/sh
# Same start command locally and on Render, which has no pre-deploy step on the free plan (R16).
set -e

# On Render, refuse to start with unsafe or missing settings (feature 005, core.W001–W010).
# The checks are warnings, so CI's `check --deploy` still passes without staging secrets.
if [ "${RENDER:-}" = "true" ]; then
  python manage.py check --deploy --fail-level WARNING
fi

python manage.py migrate --noinput
python manage.py createcachetable
exec gunicorn config.wsgi --bind "0.0.0.0:${PORT:-8000}" --workers 2
