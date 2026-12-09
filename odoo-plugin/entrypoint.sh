#!/bin/bash
# Custom entrypoint: on first boot, initialize the database and auto-install the
# ePromo procurement addon; on every subsequent boot just start Odoo. Idempotent
# via a marker file kept on the persistent odoo-data volume, so repeated
# `docker compose up` does not reinstall (and wipe) the module.
set -e

SRC_CONF=/etc/odoo/odoo.conf
DB="${ODOO_DB:-odoo}"
MARKER="/var/lib/odoo/.ucp_epromo_initialized"

# Passwords given in the environment replace the ones in the config file, so a
# server keeps them out of the repository.
CONF="$SRC_CONF"
keys=()
[ -n "$ODOO_ADMIN_PASSWD" ] && keys+=(admin_passwd)
[ -n "$ODOO_DB_PASSWORD" ] && keys+=(db_password)
if [ ${#keys[@]} -gt 0 ]; then
  CONF=/tmp/odoo.conf
  pattern=$(IFS='|'; echo "${keys[*]}")
  grep -vE "^\s*($pattern)\s*=" "$SRC_CONF" > "$CONF"
  if [ -n "$ODOO_ADMIN_PASSWD" ]; then echo "admin_passwd = $ODOO_ADMIN_PASSWD" >> "$CONF"; fi
  if [ -n "$ODOO_DB_PASSWORD" ]; then echo "db_password = $ODOO_DB_PASSWORD" >> "$CONF"; fi
  chmod 600 "$CONF"
fi

if [ ! -f "$MARKER" ]; then
  echo ">>> [ucp_epromo] First boot: creating database '$DB' and installing ${UCP_ADDON:-ucp_epromo_purchase} ..."
  INSTALL="${UCP_ADDON:-ucp_epromo_purchase}"
  if [ -n "$EXTRA_MODULES" ]; then
    INSTALL="$INSTALL,$EXTRA_MODULES"
    echo ">>> [ucp_epromo] Also installing: $EXTRA_MODULES"
  fi
  odoo -c "$CONF" -d "$DB" -i "$INSTALL" --without-demo=all --stop-after-init
  if [ -n "$SEED_SAMPLE" ] && [ -f /mnt/scripts/seed_sample.py ]; then
    echo ">>> [ucp_epromo] Seeding sample data ..."
    odoo shell -c "$CONF" -d "$DB" --no-http < /mnt/scripts/seed_sample.py || \
      echo ">>> [ucp_epromo] Seed step reported an issue (continuing)."
  fi
  touch "$MARKER"
  echo ">>> [ucp_epromo] Init complete."
elif [ -n "$UPGRADE_ON_START" ]; then
  # New plugin code (fields, views) only reaches the database through a module
  # upgrade — run it on every start so a deploy is just "copy files, restart".
  echo ">>> [ucp_epromo] Upgrading the ePromo modules ..."
  odoo -c "$CONF" -d "$DB" -u ucp_epromo_base,ucp_epromo_purchase --stop-after-init
fi

echo ">>> [ucp_epromo] Starting Odoo on http://0.0.0.0:8069 (db=$DB) ..."
exec odoo -c "$CONF" -d "$DB"
