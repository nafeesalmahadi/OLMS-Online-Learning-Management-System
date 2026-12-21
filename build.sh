#!/usr/bin/env bash
# Build script used by Render (and handy on any Linux server).
set -o errexit
pip install --upgrade pip
pip install -r requirements.txt
python manage.py collectstatic --no-input
python manage.py migrate --no-input
# Load demo content on first deploy (safe to re-run). Set SEED_DEMO=0 to skip.
if [ "${SEED_DEMO:-1}" = "1" ]; then python manage.py seed_demo; fi
