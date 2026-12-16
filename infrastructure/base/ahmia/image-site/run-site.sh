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

# ============ RE-HOST UPSTREAM'S ANTI-PHISHING ASSETS ============
# Two upstream assets hardcode ahmia.fi and actively steer users OFF this instance.
# Both are correct for the real deployment and wrong for a legitimate self-host.
#
#  1. static/opensearch_html.xml advertises a BROWSER SEARCH ENGINE whose template is
#     https://ahmia.fi/search/. The page links it with <link rel="search">, so browsers
#     auto-discover "Ahmia Search" and thereafter send queries to the public site. This
#     is the one that reads as "it keeps redirecting me to the .fi page" -- nothing is
#     redirecting; the browser is doing exactly what the page advertised.
#
#  2. css/styles.css carries an @-moz-document rule matching every URL NOT in
#     (ahmia.fi, localhost, 127.0.0.1, their two onions). On a match it HIDES
#     #ahmiaMainContent entirely, prefixes every link with "[SCAM] " and renders
#     "You are using a man-in-the-middle fake clone site -- Visit https://ahmia.fi/".
#     Firefox-only, so it looks fine in Chrome and the page is blank in Firefox.
#
# Patched at RUNTIME, not build time, so ALLOWED_HOSTS stays the single source of truth
# for this host -- changing the hostname needs no image rebuild. Both patches ASSERT,
# because a silently-missed rewrite here leaves users being sent to ahmia.fi while
# everything reports healthy.
PUBLIC_HOST="${ALLOWED_HOSTS%%,*}"
if [ -n "$PUBLIC_HOST" ]; then
  python3 - "$PUBLIC_HOST" << 'REHOST'
import pathlib, re, sys
host = sys.argv[1]
esc  = host.replace('.', r'\\.')

osd = pathlib.Path('/app/ahmia/staticfiles/opensearch_html.xml')
t = osd.read_text()
new = t.replace('https://ahmia.fi/search/', f'https://{host}/search/')
assert f'https://{host}/search/' in new, 'opensearch: rewrite did not apply'
assert 'https://ahmia.fi/search/' not in new, 'opensearch: ahmia.fi template still present'
osd.write_text(new)

css = pathlib.Path('/app/ahmia/staticfiles/css/styles.css')
c = css.read_text()
needle = '(?!https?://ahmia'
if f'https?://{esc}' not in c:
    i = c.index(needle)
    c = c[:i+3] + f'https?://{esc}|' + c[i+3:]
    css.write_text(c)
assert f'https?://{esc}' in css.read_text(), 'styles.css: host not added to allowlist'
print(f're-hosted upstream assets onto {host}')
REHOST
else
  echo "FATAL: ALLOWED_HOSTS is empty; cannot re-host upstream ahmia.fi assets" >&2
  exit 1
fi

# migrate runs on EVERY start and is idempotent: the SQLite file lives on a mounted
# volume, so a fresh volume needs the schema and an existing one is a no-op.
python3 manage.py migrate --noinput

# 3 workers, not the CPU-scaled default: every request is a blocking Elasticsearch
# query, so these are IO-bound and a large worker count only multiplies idle memory.
exec gunicorn ahmia.wsgi:application \
  --bind 0.0.0.0:8000 \
  --workers 3 \
  --timeout 120 \
  --access-logfile - \
  --error-logfile -
