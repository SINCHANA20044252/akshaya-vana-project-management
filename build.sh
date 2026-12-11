#!/usr/bin/env bash
# Render build command: bash build.sh   |   Start command: gunicorn akshaya.wsgi
set -o errexit
pip install -r requirements-prod.txt
python manage.py collectstatic --noinput
python manage.py migrate
# Optional demo data (wipes projects!): set LOAD_DEMO=1 and DEMO_PASSWORD on the first deploy only.
if [ "${LOAD_DEMO:-0}" = "1" ]; then python manage.py seed; fi
