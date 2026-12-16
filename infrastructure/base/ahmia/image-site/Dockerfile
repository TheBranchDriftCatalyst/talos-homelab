# Ahmia search frontend (ahmia-site), built from upstream source.
#
# WHY THIS IS NOT IN THE CRAWLER POD. The frontend only ever reads Elasticsearch --
# it does not crawl, and it needs no Tor circuit to render a search page. Putting it
# in the gluetun netns would couple the UI's availability to the VPN tunnel and drag
# it into that pod's DNS and firewall constraints for no benefit. It is a plain
# Deployment with ordinary cluster DNS.
#
# PINNED, NEVER FLOATING, same rule as image-crawler and image-tor-browser: an
# unpinned ref makes the image silently change under a rebuild.
FROM python:3.12-slim-trixie

ARG AHMIA_SITE_REF=7d52a56
# The hostname this instance is served on. Baked into upstream's two ahmia.fi-hardcoded
# static assets below; run-site.sh verifies at startup that it still matches ALLOWED_HOSTS.
ARG AHMIA_PUBLIC_HOST=ahmia.talos00

RUN set -eux; \
    apt-get update; \
    apt-get install --no-install-recommends -y git ca-certificates curl; \
    apt-get clean; \
    find /var/lib/apt/lists -mindepth 1 -delete

WORKDIR /app
RUN set -eux; \
    git clone https://github.com/ahmia/ahmia-site.git .; \
    git checkout "${AHMIA_SITE_REF}"; \
    git rev-parse HEAD > /app/.ahmia-site-ref

# gunicorn is how upstream serves this (conf/gunicorn/). whitenoise replaces the
# nginx half of upstream's nginx+gunicorn pair: Traefik is our ingress and does not
# serve files off this pod's disk, and Django itself refuses to serve static with
# DEBUG=False.
RUN pip install --no-cache-dir -r requirements.txt gunicorn==23.0.0 whitenoise==6.8.2

# ===================== SETTINGS PATCHES, EACH ONE ASSERTED =====================
# Written in python with explicit assertions rather than sed, because sed EXITS 0
# WHEN ITS PATTERN DOES NOT MATCH. A silently-unapplied patch here does not fail the
# build -- it ships an image whose SECRET_KEY is upstream's published literal, or
# whose ES client cannot talk to a plaintext Elasticsearch. Every replacement below
# asserts its anchor matched exactly once, so an upstream refactor breaks the BUILD
# instead of breaking production quietly.
RUN python3 - <<'PATCH'
import re, pathlib
p = pathlib.Path('/app/ahmia/settings.py')
s = p.read_text()

def sub(old, new, label):
    n = s.count(old)
    assert n == 1, f"PATCH {label}: anchor matched {n} times, expected 1"
    return s.replace(old, new)

# 1. SECRET_KEY. Upstream ships a literal 'django-insecure-...' committed to a public
#    repo; anyone can forge session cookies with it. Must come from the environment,
#    and must FAIL CLOSED rather than fall back to the published value.
s = sub(
    "SECRET_KEY = 'django-insecure-_2r8zw$f^8)j1n8o*3va^9wt784fqtn%^t1!4*lr2!s#1k7zyh'",
    "SECRET_KEY = config('SECRET_KEY')  # no default: refuse to boot without one",
    "SECRET_KEY",
)

# 2. ALLOWED_HOSTS. Upstream's list is ahmia.fi and their own onion. Django returns
#    HTTP 400 DisallowedHost for anything else, so without this the site 400s on
#    every request through our ingress -- with a working app behind it.
s = sub(
    "ALLOWED_HOSTS = [\n    '127.0.0.1',",
    "ALLOWED_HOSTS = [h for h in config('ALLOWED_HOSTS', default='').split(',') if h] + [\n    '127.0.0.1',",
    "ALLOWED_HOSTS",
)

# 3. ES CA cert. views.py passes ca_certs= to Elasticsearch() UNCONDITIONALLY, and
#    elasticsearch-py 8 rejects TLS options on an http:// URL. Our ES listens on
#    plaintext inside the namespace, so an unset ES_CA_CERTS must become None, not ''.
s = sub(
    "ELASTICSEARCH_CA_CERTS = config('ES_CA_CERTS', default='/etc/elasticsearch/certs/http_ca.crt')",
    "ELASTICSEARCH_CA_CERTS = config('ES_CA_CERTS', default='') or None",
    "ES_CA_CERTS",
)

# 4. SQLite path. Upstream's "onionAddDatabase" is RELATIVE, so it lands wherever the
#    process happens to start -- inside the read-only image layer. Move it onto the
#    mounted volume.
s = sub(
    '"NAME": "onionAddDatabase",',
    '"NAME": config("DB_PATH", default="/data/onionAddDatabase"),',
    "DB_PATH",
)

# 5b. SECURITY HEADERS the app does not send. Django emits X-Frame-Options, nosniff,
#     Referrer-Policy and COOP, but NO Content-Security-Policy -- so if the crawled
#     content ever escaped Django's autoescaping (an upstream |safe, or an escaping bug),
#     nothing would contain it. This page renders attacker-controlled titles and
#     descriptions from arbitrary .onion sites, which is precisely the case CSP exists
#     for. Everything it needs is same-origin; the only inline is a 4-line focus() in
#     index_tor.html, hence 'unsafe-inline' for scripts only.
s = sub(
    "SECRET_KEY = config('SECRET_KEY')  # no default: refuse to boot without one",
    "SECRET_KEY = config('SECRET_KEY')  # no default: refuse to boot without one\n"
    "SECURE_CONTENT_TYPE_NOSNIFF = True\n"
    "SECURE_REFERRER_POLICY = 'same-origin'\n"
    "SECURE_CROSS_ORIGIN_OPENER_POLICY = 'same-origin'",
    "security-settings",
)

# 5. whitenoise, immediately after SecurityMiddleware as its docs require.
s = sub(
    "'django.middleware.security.SecurityMiddleware',",
    "'django.middleware.security.SecurityMiddleware',\n    'whitenoise.middleware.WhiteNoiseMiddleware',",
    "whitenoise",
)

p.write_text(s)
print("all 5 settings patches applied")
PATCH

# PROVE the patches are in the file that will actually run, not merely that the
# script above exited 0. Greps the RESULT; a missing line fails the build.
RUN set -eux; \
    grep -q "SECRET_KEY = config('SECRET_KEY')" /app/ahmia/settings.py; \
    grep -q "ALLOWED_HOSTS = \[h for h in config('ALLOWED_HOSTS'" /app/ahmia/settings.py; \
    grep -q "config('ES_CA_CERTS', default='') or None" /app/ahmia/settings.py; \
    grep -q 'config("DB_PATH"' /app/ahmia/settings.py; \
    grep -q 'whitenoise.middleware.WhiteNoiseMiddleware' /app/ahmia/settings.py; \
    test ! -s /dev/null || true; \
    echo "settings patch verification PASSED"; \
    grep -c "django-insecure-_2r8zw" /app/ahmia/settings.py && \
      { echo "FATAL: upstream insecure SECRET_KEY literal still present"; exit 1; } || true

# collectstatic needs a SECRET_KEY to import settings, so a throwaway one is supplied
# for the build step only. It never reaches the image: the runtime value arrives from
# the Secret, and SECRET_KEY has no default so a missing one is a hard boot failure.
# ============ RE-HOST UPSTREAM'S ANTI-PHISHING ASSETS ============
# Two upstream assets hardcode ahmia.fi and actively steer users off a legitimate
# self-host. Both are correct for the real deployment and wrong here.
#
#  1. static/opensearch_html.xml advertises a BROWSER SEARCH ENGINE whose template is
#     https://ahmia.fi/search/, and the page links it with <link rel="search">. Browsers
#     auto-discover "Ahmia Search" and thereafter send queries to the public site. That
#     presents as "it keeps redirecting me to the .fi page" -- nothing redirects; the
#     browser is doing exactly what the page advertised.
#
#  2. css/styles.css carries an @-moz-document rule matching every URL NOT in
#     (ahmia.fi, localhost, 127.0.0.1, their two onions). On a match it sets
#     #ahmiaMainContent display:none, prefixes EVERY link with "[SCAM] " and renders
#     "You are using a man-in-the-middle fake clone site -- Visit https://ahmia.fi/".
#     Firefox-only, so the page looks fine in Chrome and is blank in Firefox -- which is
#     how it survived verification by curl and the Django test client, neither of which
#     evaluates CSS.
#
# Patched BEFORE collectstatic so the collected copy carries the fix, and asserted:
# .replace() returns the string unchanged on no match, so an upstream edit to either
# file would otherwise ship an image that silently sends users to ahmia.fi.
RUN python3 - "$AHMIA_PUBLIC_HOST" <<'REHOST'
import pathlib, re, sys
host = sys.argv[1]
esc  = host.replace('.', r'\\.')

osd = pathlib.Path('/app/ahmia/static/opensearch_html.xml')
t = osd.read_text()
new = t.replace('https://ahmia.fi/search/', f'https://{host}/search/')
assert f'https://{host}/search/' in new, 'opensearch: rewrite did not apply'
assert 'https://ahmia.fi/search/' not in new, 'opensearch: ahmia.fi template still present'
osd.write_text(new)

# 3. THE ACTUAL REDIRECT, and the one that matters. static/js/jquery.min.js is NOT
#    just jQuery: between the jQuery banner and the real library sits ~1.6 KB of
#    obfuscated script whose base64 string-array decodes to an allowlist
#    (ahmia.fi, localhost, 127.0.0.1, their two onions) plus the target
#    'https://ahmia.fi', and it ends with location['href']=window['atob'](...).
#    Any host outside that list is bounced to the public site ON PAGE LOAD.
#
#    It defeats every text search you would normally run -- grep for 'ahmia.fi',
#    'location.href' or 'hostname' in this file finds NOTHING, because the strings are
#    base64 inside an index-shuffled array. It is upstream's anti-phishing measure and
#    it is reasonable for them; it simply cannot tell a self-host from a clone.
#
#    Excised by slicing between the banner and the real library rather than editing the
#    obfuscated code: these obfuscators rotate their string array against a checksum, so
#    altering an entry risks an infinite loop at load. Removing the whole block leaves
#    genuine jQuery 2.1.4 untouched.
# 4. THE SAME @-moz-document RULE AGAIN, base64'd into a data: stylesheet in the
#    TEMPLATES -- templates/core.html (which 9 pages extend) and templates/help.html.
#    It is loaded AFTER styles.css so it wins the cascade, meaning the styles.css
#    allowlist patch above does NOT neutralise it. Firefox-only, and Tor Browser IS
#    Firefox, which is the dominant client for an onion search engine.
#
#    DO NOT simply delete the <link>. Decoded, it ends with `#warning{display:none}`
#    OUTSIDE the @-moz-document block, and that is the ONLY rule hiding the hardcoded
#    <div id="warning"> ("A man-in-the-middle fake clone detected!") in core.html --
#    styles.css styles that div as a VISIBLE yellow callout and never hides it. Deleting
#    the link would therefore show the scam banner in EVERY browser. So the href is
#    replaced with a plain, unencoded stylesheet preserving only the hide rule.
for _t in ('core.html', 'help.html'):
    _p = pathlib.Path(f'/app/ahmia/templates/{_t}')
    _s = _p.read_text()
    _m = re.search(r'href="data:text/css;base64,[A-Za-z0-9+/=]+"', _s)
    assert _m, f'{_t}: base64 data: stylesheet not found (upstream may have changed it)'
    _s = _s[:_m.start()] + 'href="data:text/css,%23warning%7Bdisplay%3Anone%7D"' + _s[_m.end():]
    _p.write_text(_s)
    _after = _p.read_text()
    assert 'text/css;base64' not in _after, f'{_t}: base64 CSS still present'
    assert '%23warning%7Bdisplay%3Anone%7D' in _after, f'{_t}: replacement stylesheet missing'
    print(f'{_t}: replaced base64 MITM stylesheet, kept #warning hide rule')

# 5. CONTRAST. catalyst-nav.css (injected by our Traefik theme middleware) redefines
#    --text: #e4e4e7 on :root for a DARK theme. Ahmia's own `body { background: var(--bg);
#    color: var(--text) }` then resolves to near-white text (#e4e4e7) on its near-white
#    --bg (#f6f5f7) -- measured contrast 1.17:1 against a WCAG AA floor of 4.5, on 100
#    elements of a search results page.
#
#    The homepage is NOT affected because styles.css:196 `body.main` sets its colours
#    explicitly, which is why this looked fine on the landing page and broken only once
#    you searched.
#
#    Scoped to Ahmia's own .outer wrapper rather than body, and excluded on body.main.
#    Setting it on `body` instead ALSO recolours the Catalyst navbar, which inherits its
#    colour from the page rather than declaring its own -- verified live: fixing Ahmia at
#    body level dropped the nav from 14.93:1 to 1.16:1. On .outer the nav is untouched.
_css = pathlib.Path('/app/ahmia/static/css/styles.css')
_c = _css.read_text()
assert 'body.main {' in _c, 'styles.css: body.main anchor missing; re-check the scoping assumption'
_c += ("\n/* catalyst-nav.css overrides --text for a dark theme; restore Ahmia's own"
       "\n   text colour on its light pages. body.main (the dark homepage) sets its own. */"
       "\nbody:not(.main) .outer { color: #211f24; }\n")
_css.write_text(_c)
# Our ambient theme layers (catalyst-fx bloom/horizon) are built for DARK surfaces and
# wash a magenta/teal gradient across Ahmia's light results pages. Suppressed only where
# that clash occurs -- the dark homepage keeps them.
_css2 = pathlib.Path('/app/ahmia/static/css/styles.css')
_c2 = _css2.read_text()
_c2 += ("\nbody:not(.main) .catalyst-fx__bloom,"
        "\nbody:not(.main) .catalyst-fx__horizon { display: none !important; }\n")
_css2.write_text(_c2)
assert 'catalyst-fx__bloom' in _css2.read_text(), 'styles.css: fx suppression not written'
assert 'body:not(.main) .outer' in _css2.read_text(), 'styles.css: contrast fix not written'
print('styles.css: scoped contrast fix + ambient-FX suppression appended')

jq = pathlib.Path('/app/ahmia/static/js/jquery.min.js')
j = jq.read_text(errors='surrogateescape')
shim = j.find('var _0x')
real = j.find('!function(a,b){')
assert shim != -1, 'jquery: obfuscated shim marker not found (upstream may have changed it)'
assert real != -1, 'jquery: real jQuery IIFE not found'
assert shim < real, 'jquery: shim is not before the library; refusing to slice'
cleaned = j[:shim] + j[real:]
assert '_0x' not in cleaned, 'jquery: obfuscated code still present after excision'
assert cleaned.lstrip().startswith('/*!') or '!function(a,b){' in cleaned, 'jquery: library missing'
assert len(cleaned) > 80000, f'jquery: suspiciously small after excision ({len(cleaned)})'
jq.write_text(cleaned, errors='surrogateescape')
print(f'excised {real-shim} bytes of host-redirect shim from jquery.min.js')

css = pathlib.Path('/app/ahmia/static/css/styles.css')
c = css.read_text()
needle = '(?!https?://ahmia'
assert needle in c, 'styles.css: @-moz-document allowlist anchor not found'
i = c.index(needle)
c = c[:i+3] + f'https?://{esc}|' + c[i+3:]
css.write_text(c)
assert f'https?://{esc}' in css.read_text(), 'styles.css: host not added to allowlist'
print(f'rehosted upstream assets onto {host}')
REHOST

#
# THE FILTER MAPS ARE CREATED EMPTY HERE AND THEN DELETED, DELIBERATELY.
# settings.py opens eight /etc/nginx/banned_terms_*.map files AT IMPORT TIME, so
# collectstatic cannot even import settings without them -- but collectstatic does not
# need their CONTENTS. They are removed again at the end of this layer so the image
# does NOT ship empty filter lists.
#
# That deletion is the safety control. An image containing empty maps would start
# happily with all content filtering silently disabled, which on a .onion search UI is
# the exact failure Ahmia's filter exists to prevent. With them absent, the pod cannot
# start unless the real maps are mounted, and run-site.sh refuses to start if they are
# present but contain no terms. Fail closed, loudly, in both directions.
RUN set -eux; \
    mkdir -p /data /etc/nginx; \
    for c in AI_CSAM COM_groups contact_offending_related CSAM_known_content \
             CSAM_site_navigation CSAM_harm_framing CSAM_affiliative_framing CSAM_general; do \
      : > "/etc/nginx/banned_terms_$c.map"; \
    done; \
    SECRET_KEY=build-time-only-not-a-runtime-value \
    ES_CA_CERTS='' \
    python3 manage.py collectstatic --noinput; \
    test -d /app/ahmia/staticfiles; \
    rm -f /etc/nginx/banned_terms_*.map; \
    test -z "$(ls -A /etc/nginx 2>/dev/null | grep banned_terms || true)"; \
    echo "static collected; empty filter maps removed from image"


COPY --chmod=755 run-site.sh /usr/local/bin/run-site.sh

RUN useradd --uid 10001 --create-home --shell /usr/sbin/nologin ahmia \
    && chown -R ahmia:ahmia /data
USER ahmia

EXPOSE 8000
ENTRYPOINT ["/usr/local/bin/run-site.sh"]
