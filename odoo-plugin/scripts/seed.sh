#!/bin/bash
# Reusable wrapper to (re)seed the ePromo sample data into the running stack.
# Usage:
#   ./scripts/seed.sh
#   EPROMO_CLIENT_ID=reg_xxx EPROMO_COMPANY="UAB Foo" ./scripts/seed.sh
set -e
ROOT="$(cd "$(dirname "$0")/.." && pwd)"

MSYS_NO_PATHCONV=1 docker compose exec -T \
  -e EPROMO_CLIENT_ID="${EPROMO_CLIENT_ID:-}" \
  -e EPROMO_COMPANY="${EPROMO_COMPANY:-}" \
  -e EPROMO_BASE_URL="${EPROMO_BASE_URL:-}" \
  odoo odoo shell -c /etc/odoo/odoo.conf -d odoo --no-http < "$ROOT/scripts/seed_sample.py"
