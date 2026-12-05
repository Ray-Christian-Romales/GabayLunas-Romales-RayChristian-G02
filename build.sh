#!/usr/bin/env bash
# Exit on error
set -o errexit

pip install -r requirements.txt
python manage.py collectstatic --no-input
python manage.py migrate

# Optional admin: only runs when DJANGO_SUPERUSER_EMAIL is set on Render.
# This project logs in by email and needs DJANGO_SUPERUSER_PASSWORD, _FIRST_NAME and _LAST_NAME too.
if [[ -n "$DJANGO_SUPERUSER_EMAIL" ]]; then
  python manage.py createsuperuser --noinput || true
fi
