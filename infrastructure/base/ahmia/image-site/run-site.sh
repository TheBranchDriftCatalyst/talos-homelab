#!/bin/sh
# Entry point for the Ahmia search frontend.
set -eu

echo "ahmia-site starting (upstream ref: $(cat /app/.ahmia-site-ref 2> /dev/null || echo unknown))"

# ===================== CONTENT FILTER GATE, FAIL CLOSED =====================
# settings.py imports eight /etc/nginx/banned_terms_*.map files and builds the term
# list that filters search results. Ahmia treats that filter as non-negotiable: every
# category is CSAM-related, and the project does not publish the lists.
#
# The image deliberately ships NO map files, so a missing mount is already a hard
# failure at import. This gate closes the other half -- maps that are MOUNTED BUT
# EMPTY. Django imports those without complaint and serves unfiltered .onion search
# results, which looks completely healthy from the outside. Refuse instead.
#
# To run deliberately unfiltered, set AHMIA_ALLOW_EMPTY_FILTERS=yes. It is a loud,
# auditable, single-purpose switch; there is no way to reach that state by accident.
MISSING=""
for c in AI_CSAM COM_groups contact_offending_related CSAM_known_content \
  CSAM_site_navigation CSAM_harm_framing CSAM_affiliative_framing CSAM_general; do
  [ -f "/etc/nginx/banned_terms_$c.map" ] || MISSING="$MISSING $c"
done
if [ -n "$MISSING" ]; then
  echo "FATAL: filter map(s) not mounted:$MISSING" >&2
  echo "       mount the banned-terms ConfigMap at /etc/nginx/ -- see filter-terms/README.md" >&2
  exit 1
fi

# Count real terms the same way settings.read_filter_terms does, so this gate and the
# app agree on what counts as a term rather than approximating it.
TERMS=$(cat /etc/nginx/banned_terms_*.map 2> /dev/null |
  grep -c '^"~\*.*" 1;[[:space:]]*$' || true)
echo "content filter: ${TERMS} term(s) loaded across 8 categories"
if [ "$TERMS" -eq 0 ]; then
  if [ "${AHMIA_ALLOW_EMPTY_FILTERS:-no}" = "yes" ]; then
    echo "WARNING: starting with ZERO filter terms because AHMIA_ALLOW_EMPTY_FILTERS=yes." >&2
    echo "WARNING: search results are UNFILTERED." >&2
  else
    echo "FATAL: filter maps are mounted but contain zero terms." >&2
    echo "       Django would start and serve UNFILTERED .onion search results." >&2
    echo "       Populate infrastructure/base/ahmia/filter-terms/, or set" >&2
    echo "       AHMIA_ALLOW_EMPTY_FILTERS=yes to accept that deliberately." >&2
    exit 1
  fi
fi

# ======== VERIFY THE RE-HOSTED ASSETS MATCH THIS HOST (read-only) ========
# The rewrite itself happens at BUILD time (see Dockerfile): /app/ahmia/staticfiles is
# root-owned and the container runs as uid 10001, so a runtime rewrite dies with
# PermissionError -- and making the app able to rewrite its own served assets is a
# worse trade than baking the host in. This check exists so the baked value and
# ALLOWED_HOSTS cannot silently drift: if they do, the page advertises a browser search
# engine for the WRONG host and users get sent there with nothing reporting a fault.
PUBLIC_HOST="${ALLOWED_HOSTS%%,*}"
OSD=/app/ahmia/staticfiles/opensearch_html.xml
if ! grep -q "https://$PUBLIC_HOST/search/" "$OSD" 2> /dev/null; then
  echo "FATAL: opensearch descriptor does not advertise $PUBLIC_HOST." >&2
  echo "       It currently says: $(grep -o 'template=\"[^\"]*\"' "$OSD" 2> /dev/null)" >&2
  echo "       Rebuild the image with --build-arg AHMIA_PUBLIC_HOST=$PUBLIC_HOST." >&2
  exit 1
fi
if grep -q 'ahmia\.fi/search/' "$OSD" 2> /dev/null; then
  echo "FATAL: opensearch descriptor still advertises ahmia.fi -- browsers would send" >&2
  echo "       every query to the public site. Rebuild the image." >&2
  exit 1
fi
echo "re-hosted assets verified for $PUBLIC_HOST"

# migrate runs on EVERY start and is idempotent: the SQLite file lives on a mounted
# volume, so a fresh volume needs the schema and an existing one is a no-op.
# --run-syncdb IS REQUIRED, not belt-and-braces. The `ahmia` app ships NO migrations
# package, so a plain `migrate` creates only Django's own tables (sessions) and silently
# skips ahmia_bannedwebsite / ahmia_hiddenwebsite. The app starts, the homepage renders,
# search works -- and then EVERY result click 500s on
# `OperationalError: no such table: ahmia_bannedwebsite`, because onion_redirect records
# the click through that model. Nothing in the startup log hints at it.
python3 manage.py migrate --run-syncdb --noinput

# 3 workers, not the CPU-scaled default: every request is a blocking Elasticsearch
# query, so these are IO-bound and a large worker count only multiplies idle memory.
exec gunicorn ahmia.wsgi:application \
  --bind 0.0.0.0:8000 \
  --workers 3 \
  --timeout 120 \
  --access-logfile - \
  --error-logfile -
