# Ahmia Crawler Telemetry Console Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Give the Ahmia crawler an operator-readable telemetry page, so answering "is it working?" stops requiring a pod log tail and hand-written Elasticsearch queries.

**Architecture:** A feature-flagged, server-rendered Django page in the Ahmia fork. Three read-only sources — Elasticsearch aggregations for corpus shape, Loki for crawl rate and liveness, Loki for memory headroom — each wrapped in a result type that carries an explicit `ok`/`warn`/`err`/`idle` state plus the timestamp of the data behind it. The browser never contacts a data source; Django queries everything server-side and renders HTML. No JavaScript anywhere.

**Tech Stack:** Django 4 (templates, no DRF), `elasticsearch-py` (already a dependency, client already built in `views.py`), `urllib.request` for Loki (stdlib — no new dependency), `python-decouple` for settings, Django's built-in test runner.

**Spec:** `docs/superpowers/specs/2026-12-16-ahmia-ops-console.md`

## Global Constraints

- **Feature flag:** `OPS_CONSOLE_ENABLED = config('OPS_CONSOLE_ENABLED', cast=bool, default=False)`. Default OFF. Checked at **URL registration**, not inside the view — a view that exists and refuses is still a route.
- **Disabled, or wrong host, means HTTP 404** — never 403, never an empty page. A 403 confirms the path exists.
- **The browser never contacts a data source.** No `<script>`, no datasource hostname, no client-side fetch, no endpoint that forwards a client-supplied query. Every query is built server-side from a fixed template.
- **Fail visible:** a failed query renders an explicit `err` state naming the source. Never a `0`, never a blank.
- **`idle` and `err` must render differently.** A legitimately-empty result and a broken query are different states.
- Loki is at `http://loki.monitoring.svc.cluster.local:3100` — **verified reachable from the site pod**. Queries need header `X-Scope-OrgID: anonymous`.
- Elasticsearch index alias is `latest-tor`; `settings.ELASTICSEARCH_SERVER` has a **trailing slash**, so always join with `.rstrip('/')`.
- CSS classes already exist and must be reused, not reinvented: `.ahmia-panel`/`__head`, `.ahmia-kv`/`__v`, `.ahmia-table`, `.ahmia-num`, `.ahmia-chip` with `--ok`/`--warn`/`--err`/`--idle`, `.ahmia-eyebrow`, `.ahmia-meta`.
- Multi-line `{# #}` Django comments **render as visible page text** — single-line only, or use `{% comment %}`. The image build has a guard that fails on them.
- Static files are collected at image build time; editing `static/` requires an image rebuild.
- Tests: `python manage.py test ahmia` from `site/`. This plan **establishes** the fork's test suite — there is none today.
- Commit messages: conventional-commit prefix, no AI/Claude/Anthropic attribution (a git hook rejects it).

---

### Task 1: Test scaffold + the two 404 gates

**Files:**
- Create: `site/ahmia/tests/__init__.py`
- Create: `site/ahmia/tests/test_ops_gates.py`
- Create: `site/ahmia/opsgate.py`
- Modify: `site/ahmia/settings.py` (add `OPS_CONSOLE_ENABLED`)

**Interfaces:**
- Produces: `settings.OPS_CONSOLE_ENABLED` (bool); `opsgate.OnionHostMiddleware` (Django middleware class); `opsgate.is_onion_host(host: str) -> bool`.

- [ ] **Step 1: Write the failing test**

```python
"""The two ways this console must be ABSENT, not merely refusing.

NO CLUSTER, NO NETWORK. Pure Django test client.

Both gates return 404 rather than 403 on purpose: a 403 confirms the path exists, which
is exactly the fact an operator surface should not volunteer to an anonymous visitor on a
hidden service.
"""
from django.test import TestCase, override_settings

from ahmia.opsgate import is_onion_host

ONION = "qzvowhtanqgydserwphcenxcwe5hfvp22u6t4vqajcie4tlljssdu5ad.onion"
CLEAR = "ahmia.talos00"


class OnionHostDetectionTests(TestCase):
    def test_onion_host_detected(self):
        self.assertTrue(is_onion_host(ONION))

    def test_onion_host_detected_with_port(self):
        self.assertTrue(is_onion_host(f"{ONION}:80"))

    def test_clearnet_host_is_not_onion(self):
        self.assertFalse(is_onion_host(CLEAR))

    def test_substring_onion_is_not_a_match(self):
        """A host merely CONTAINING 'onion' is not a hidden service. Matching on
        substring would block a legitimate host named e.g. onions.example.com."""
        self.assertFalse(is_onion_host("onions.example.com"))


@override_settings(OPS_CONSOLE_ENABLED=False)
class FlagOffTests(TestCase):
    def test_route_absent_when_flag_off(self):
        """OFF must mean ABSENT. An empty-but-present page advertises a feature and
        invites someone to go looking for the switch."""
        self.assertEqual(self.client.get("/ops/").status_code, 404)
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd site && python manage.py test ahmia.tests.test_ops_gates -v2`
Expected: FAIL — `ModuleNotFoundError: No module named 'ahmia.opsgate'`.

- [ ] **Step 3: Write the gate module and the setting**

Create `site/ahmia/opsgate.py`:

```python
"""Both gates that keep the operator console out of places it must not appear.

Neither is enforced in a template or by the obscurity of the URL, because both are
security controls and a control nobody can test is a control nobody can trust.
"""
from django.conf import settings
from django.http import Http404


def is_onion_host(host):
    """True if this request arrived over the Tor hidden service.

    Matches the LABEL, not a substring: 'onions.example.com' contains 'onion' and is an
    ordinary clearnet host. Port is stripped because Host carries it and '.onion:80'
    would otherwise fail to match.
    """
    if not host:
        return False
    hostname = host.split(":", 1)[0].rstrip(".").lower()
    return hostname.endswith(".onion")


class OnionHostMiddleware:
    """404 any /ops/ request that arrived over the hidden service.

    404 and not 403: a 403 confirms the path exists. The onion serves public search, and
    on that path the v3 client-authorization key IS the authentication -- there is no SSO
    in front of it, so an operator surface there is a different trust domain entirely.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if request.path.startswith("/ops/") and is_onion_host(request.get_host()):
            raise Http404("not available on this host")
        return self.get_response(request)
```

In `site/ahmia/settings.py`, directly after the `ALLOWED_HOSTS` block, add:

```python
# FORK: the entire operator-telemetry layer, gated. Default False so base Ahmia runs
# exactly as upstream -- no route, no middleware, no Elasticsearch aggregation, and no
# attempt to reach Loki. A fork that is inert by default cannot break an upstream rebase
# and can be deleted in one commit if it stops earning its keep.
OPS_CONSOLE_ENABLED = config('OPS_CONSOLE_ENABLED', cast=bool, default=False)
```

And append to the `MIDDLEWARE` list, as the last entry:

```python
    'ahmia.opsgate.OnionHostMiddleware',
```

- [ ] **Step 4: Run test to verify it passes**

Run: `cd site && python manage.py test ahmia.tests.test_ops_gates -v2`
Expected: PASS — 5 tests.

- [ ] **Step 5: Prove the gates can fail**

A guard never seen failing has not been tested. Run each mutation, confirm RED, revert, confirm GREEN:

1. In `opsgate.py` change `hostname.endswith(".onion")` to `"onion" in hostname` → `test_substring_onion_is_not_a_match` must fail.
2. Change `raise Http404(...)` to `from django.http import HttpResponseForbidden; return HttpResponseForbidden()` → Task 3's host test will fail (note this in the report; it is not yet written).

Record the exact command and output for mutation 1 in the report.

- [ ] **Step 6: Commit**

```bash
git add site/ahmia/opsgate.py site/ahmia/tests/__init__.py site/ahmia/tests/test_ops_gates.py site/ahmia/settings.py
git commit -m "feat(ops): feature flag and the two 404 gates

Establishes the fork's first test suite, around the two places this console must
be ABSENT rather than merely refusing: when the flag is off, and when the request
arrived over the hidden service.

404 and not 403 in both cases. A 403 confirms the path exists, which is precisely
the fact an operator surface should not volunteer to an anonymous visitor -- and
the onion has no SSO in front of it, so that path is a different trust domain.

Host matching is on the LABEL, not a substring: 'onions.example.com' contains
'onion' and is an ordinary clearnet host."
```

---

### Task 2: The result type — where ok, idle and err stop looking alike

**Files:**
- Create: `site/ahmia/opsdata.py`
- Create: `site/ahmia/tests/test_ops_result.py`

**Interfaces:**
- Produces: `opsdata.Panel` with constructors `Panel.ok(value, *, detail=None, as_of=None)`, `Panel.idle(detail)`, `Panel.warn(value, detail)`, `Panel.err(source, exc)`; attributes `.state` (one of `"ok"`,`"warn"`,`"err"`,`"idle"`), `.value`, `.detail`, `.as_of`, `.chip_class` (e.g. `"ahmia-chip ahmia-chip--ok"`), `.is_err` (bool).

- [ ] **Step 1: Write the failing test**

```python
"""The distinction this whole console depends on.

A query that legitimately returned nothing and a query that FAILED are different facts.
Rendering both as 0 is the defect class this repo keeps hitting -- a confident number
that was never computed. These tests exist so the two can never collapse into each other.
"""
from django.test import TestCase

from ahmia.opsdata import Panel


class PanelStateTests(TestCase):
    def test_ok_carries_value_and_timestamp(self):
        p = Panel.ok(33402, as_of="2026-12-16T23:58:44Z")
        self.assertEqual(p.state, "ok")
        self.assertEqual(p.value, 33402)
        self.assertEqual(p.as_of, "2026-12-16T23:58:44Z")
        self.assertFalse(p.is_err)

    def test_idle_is_not_zero(self):
        """An empty result must not render as a number at all."""
        p = Panel.idle("no documents in window")
        self.assertEqual(p.state, "idle")
        self.assertIsNone(p.value)
        self.assertFalse(p.is_err)

    def test_err_is_not_zero_and_names_its_source(self):
        """The operator must be able to tell WHICH source broke."""
        p = Panel.err("elasticsearch", ConnectionError("refused"))
        self.assertEqual(p.state, "err")
        self.assertIsNone(p.value)
        self.assertTrue(p.is_err)
        self.assertIn("elasticsearch", p.detail)

    def test_err_never_exposes_a_value(self):
        """Guards the exact failure being prevented: a broken query must have no number
        to render, structurally, not by the template remembering to check."""
        p = Panel.err("loki", TimeoutError())
        self.assertIsNone(p.value)

    def test_chip_classes_are_distinct_per_state(self):
        classes = {
            Panel.ok(1).chip_class,
            Panel.warn(1, "stale").chip_class,
            Panel.err("es", ValueError()).chip_class,
            Panel.idle("none").chip_class,
        }
        self.assertEqual(len(classes), 4, "each state needs its own visual treatment")

    def test_err_detail_does_not_leak_credentials(self):
        """Exception text from an auth failure can carry a URL with embedded basic-auth.
        The panel must name the source, never echo the exception verbatim."""
        exc = ConnectionError("failed: http://elastic:hunter2@es.internal:9200")
        p = Panel.err("elasticsearch", exc)
        self.assertNotIn("hunter2", p.detail)
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd site && python manage.py test ahmia.tests.test_ops_result -v2`
Expected: FAIL — `ModuleNotFoundError: No module named 'ahmia.opsdata'`.

- [ ] **Step 3: Write the Panel type**

Create `site/ahmia/opsdata.py`:

```python
"""Telemetry sources for the operator console, and the result type they all return.

Every source returns a Panel. A Panel in the `err` state structurally HAS NO VALUE --
not None-that-renders-as-zero, but no number for a template to reach for. That is the
point of the type: a broken query cannot accidentally render as a confident 0, because
there is nothing there to render.
"""


class Panel:
    """One number or table cell, plus the state and provenance needed to trust it."""

    __slots__ = ("state", "value", "detail", "as_of")

    def __init__(self, state, value, detail, as_of):
        self.state = state
        self.value = value
        self.detail = detail
        self.as_of = as_of

    @classmethod
    def ok(cls, value, *, detail=None, as_of=None):
        return cls("ok", value, detail, as_of)

    @classmethod
    def warn(cls, value, detail, *, as_of=None):
        return cls("warn", value, detail, as_of)

    @classmethod
    def idle(cls, detail):
        """A legitimately empty result. Carries NO value -- 'nothing matched' is not 0."""
        return cls("idle", None, detail, None)

    @classmethod
    def err(cls, source, exc):
        """A failed query. Names the source; never echoes the exception.

        Exception text from a connection failure can contain a URL with embedded basic
        auth, so only the exception's TYPE is reported alongside the source name.
        """
        return cls("err", None, f"{source} unavailable ({type(exc).__name__})", None)

    @property
    def is_err(self):
        return self.state == "err"

    @property
    def chip_class(self):
        return f"ahmia-chip ahmia-chip--{self.state}"
```

- [ ] **Step 4: Run test to verify it passes**

Run: `cd site && python manage.py test ahmia.tests.test_ops_result -v2`
Expected: PASS — 6 tests.

- [ ] **Step 5: Prove the value-suppression guard can fail**

Change `Panel.err` to `return cls("err", 0, ...)` and run the suite — `test_err_is_not_zero_and_names_its_source` and `test_err_never_exposes_a_value` must both go RED. Revert and confirm GREEN. Record both outputs in the report.

- [ ] **Step 6: Commit**

```bash
git add site/ahmia/opsdata.py site/ahmia/tests/test_ops_result.py
git commit -m "feat(ops): a result type where broken and empty cannot look alike

A query that legitimately matched nothing and a query that FAILED are different
facts, and rendering both as 0 is the defect this console exists to avoid -- a
confident number that was never computed.

Panel.err structurally carries NO value. Not None-that-renders-as-zero: there is
nothing for a template to reach for, so the mistake is unavailable rather than
merely discouraged.

err() names the source and reports only the exception TYPE, because connection
failures routinely carry a URL with embedded basic auth in their message."
```

---

### Task 3: The Elasticsearch source — corpus shape

**Files:**
- Modify: `site/ahmia/opsdata.py`
- Create: `site/ahmia/tests/test_ops_elastic.py`

**Interfaces:**
- Consumes: `Panel` from Task 2.
- Produces: `opsdata.corpus_panels(es_client, index="latest-tor") -> dict` with keys `documents`, `domains`, `banned_ratio`, `content_types`, `freshness` — each a `Panel`.

- [ ] **Step 1: Write the failing test**

```python
"""The Elasticsearch source, against a fake client.

NO CLUSTER. The fake is deliberately crude: these tests check how the code REACTS to
shapes Elasticsearch returns, not that elasticsearch-py works.

The freshness tests are the ones that matter. A document count is not health -- it means
'something wrote to ES at some point' -- so the freshness panel is the only corpus panel
allowed to carry a liveness implication, and it must degrade.
"""
from datetime import datetime, timedelta, timezone

from django.test import TestCase

from ahmia.opsdata import Panel, corpus_panels


class FakeES:
    def __init__(self, count=None, aggs=None, exc=None):
        self._count, self._aggs, self._exc = count, aggs or {}, exc

    def count(self, **kwargs):
        if self._exc:
            raise self._exc
        return {"count": self._count}

    def search(self, **kwargs):
        if self._exc:
            raise self._exc
        return {"aggregations": self._aggs, "hits": {"total": {"value": self._count or 0}}}


def _iso(dt):
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


class CorpusPanelTests(TestCase):
    def test_document_count_renders_ok(self):
        p = corpus_panels(FakeES(count=33402, aggs={
            "domains": {"value": 1204},
            "banned": {"buckets": [{"key": 0, "doc_count": 33000}, {"key": 1, "doc_count": 402}]},
            "ctypes": {"buckets": [{"key": "text/html", "doc_count": 33000}]},
            "newest": {"value_as_string": _iso(datetime.now(timezone.utc))},
        }))
        self.assertEqual(p["documents"].state, "ok")
        self.assertEqual(p["documents"].value, 33402)

    def test_every_panel_errs_when_elasticsearch_is_down(self):
        """Not one zero anywhere. A monitoring surface that reports healthy while blind
        is worse than one that is plainly broken."""
        p = corpus_panels(FakeES(exc=ConnectionError("refused")))
        for name, panel in p.items():
            self.assertTrue(panel.is_err, f"{name} should be err")
            self.assertIsNone(panel.value, f"{name} must carry no value")

    def test_freshness_ok_when_recent(self):
        now = datetime.now(timezone.utc)
        p = corpus_panels(FakeES(count=1, aggs={
            "domains": {"value": 1}, "banned": {"buckets": []}, "ctypes": {"buckets": []},
            "newest": {"value_as_string": _iso(now - timedelta(minutes=5))},
        }))
        self.assertEqual(p["freshness"].state, "ok")

    def test_freshness_warns_past_six_hours(self):
        now = datetime.now(timezone.utc)
        p = corpus_panels(FakeES(count=1, aggs={
            "domains": {"value": 1}, "banned": {"buckets": []}, "ctypes": {"buckets": []},
            "newest": {"value_as_string": _iso(now - timedelta(hours=7))},
        }))
        self.assertEqual(p["freshness"].state, "warn")

    def test_freshness_errs_past_twenty_four_hours(self):
        now = datetime.now(timezone.utc)
        p = corpus_panels(FakeES(count=1, aggs={
            "domains": {"value": 1}, "banned": {"buckets": []}, "ctypes": {"buckets": []},
            "newest": {"value_as_string": _iso(now - timedelta(hours=25))},
        }))
        self.assertEqual(p["freshness"].state, "err")

    def test_empty_index_is_idle_not_zero_documents(self):
        """A brand-new deployment has an empty index. That is not a fault, and it is not
        the number 0 -- it is 'nothing has been crawled yet'."""
        p = corpus_panels(FakeES(count=0, aggs={
            "domains": {"value": 0}, "banned": {"buckets": []}, "ctypes": {"buckets": []},
            "newest": {},
        }))
        self.assertEqual(p["freshness"].state, "idle")
        self.assertIsNone(p["freshness"].value)
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd site && python manage.py test ahmia.tests.test_ops_elastic -v2`
Expected: FAIL — `ImportError: cannot import name 'corpus_panels'`.

- [ ] **Step 3: Implement the source**

Append to `site/ahmia/opsdata.py`:

```python
from datetime import datetime, timezone

# Freshness thresholds. These are the ONLY corpus numbers allowed to imply liveness.
FRESHNESS_WARN_HOURS = 6
FRESHNESS_ERR_HOURS = 24


def _parse_iso(value):
    return datetime.strptime(value, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)


def corpus_panels(es_client, index="latest-tor"):
    """Shape of the crawled corpus: how much, how varied, how fresh.

    ONE request, not five. Every number below comes from a single search with
    size=0, so a panel cannot show figures computed seconds apart and silently
    disagree with itself.

    The aggregations are only legal because of the mapping: `domain` and `content_type`
    are `keyword` (terms/cardinality need an exact-value field) and `updated_on` is a
    `date`. On `text` fields these would fail or, worse, aggregate on analysed tokens
    and return confidently wrong answers.
    """
    body = {
        "size": 0,
        "aggs": {
            "domains": {"cardinality": {"field": "domain"}},
            "banned": {"terms": {"field": "is_banned"}},
            "ctypes": {"terms": {"field": "content_type", "size": 8}},
            "newest": {"max": {"field": "updated_on"}},
        },
    }
    try:
        res = es_client.search(index=index, body=body)
    except Exception as exc:  # noqa: BLE001 -- any failure is the same fact: we are blind
        return {k: Panel.err("elasticsearch", exc)
                for k in ("documents", "domains", "banned_ratio", "content_types", "freshness")}

    aggs = res.get("aggregations", {})
    total = res.get("hits", {}).get("total", {}).get("value", 0)
    now = datetime.now(timezone.utc)

    buckets = {b["key"]: b["doc_count"] for b in aggs.get("banned", {}).get("buckets", [])}
    banned = buckets.get(1, 0) + buckets.get(True, 0)

    newest_raw = aggs.get("newest", {}).get("value_as_string")
    if not newest_raw:
        freshness = Panel.idle("nothing crawled yet")
    else:
        age_h = (now - _parse_iso(newest_raw)).total_seconds() / 3600.0
        if age_h >= FRESHNESS_ERR_HOURS:
            freshness = Panel.err("index freshness", TimeoutError())
        elif age_h >= FRESHNESS_WARN_HOURS:
            freshness = Panel.warn(newest_raw, f"{age_h:.1f}h since last document", as_of=newest_raw)
        else:
            freshness = Panel.ok(newest_raw, detail=f"{age_h:.1f}h ago", as_of=newest_raw)

    ctypes = [(b["key"], b["doc_count"]) for b in aggs.get("ctypes", {}).get("buckets", [])]

    return {
        "documents": Panel.ok(total, as_of=newest_raw),
        "domains": Panel.ok(aggs.get("domains", {}).get("value", 0), as_of=newest_raw),
        "banned_ratio": Panel.ok(banned, detail=f"of {total} documents", as_of=newest_raw),
        "content_types": (Panel.ok(ctypes, as_of=newest_raw) if ctypes
                          else Panel.idle("no content types recorded")),
        "freshness": freshness,
    }
```

- [ ] **Step 4: Run test to verify it passes**

Run: `cd site && python manage.py test ahmia.tests.test_ops_elastic -v2`
Expected: PASS — 6 tests.

- [ ] **Step 5: Prove the blind-source guard can fail**

Change the `except` branch to `return {k: Panel.ok(0) for k in (...)}` and run — `test_every_panel_errs_when_elasticsearch_is_down` must go RED, naming a panel that reported `ok` while blind. Revert, confirm GREEN. Record both in the report.

- [ ] **Step 6: Commit**

```bash
git add site/ahmia/opsdata.py site/ahmia/tests/test_ops_elastic.py
git commit -m "feat(ops): corpus panels from one Elasticsearch request

Document count, unique domains, blocklist hits, content types and freshness, all
from a SINGLE size=0 search -- so no panel can show figures computed seconds apart
and silently disagree with itself.

The aggregations are legal only because of the mapping: domain and content_type
are keyword, updated_on is a date. On text fields they would fail or aggregate
analysed tokens and return confidently wrong answers.

Freshness is the only corpus panel allowed to imply liveness, and it degrades --
warn past 6h, err past 24h. A document count means 'something wrote to ES at some
point', which is not the same as 'the crawler is running', and it will be read as
if it were unless something else carries that meaning."
```

---

### Task 4: The Loki source — crawl rate, liveness, memory headroom

**Files:**
- Modify: `site/ahmia/opsdata.py`
- Create: `site/ahmia/tests/test_ops_loki.py`
- Modify: `site/ahmia/settings.py` (add `LOKI_URL`)

**Interfaces:**
- Consumes: `Panel` from Task 2.
- Produces: `opsdata.parse_logstats(line: str) -> dict | None`; `opsdata.parse_memusage(line: str) -> int | None`; `opsdata.crawler_panels(fetch) -> dict` with keys `crawl_rate`, `pages_total`, `items_total`, `memory` — each a `Panel`. `fetch` is a callable `(query: str) -> list[str]` returning log lines newest-first, so tests inject lines without any network.

- [ ] **Step 1: Write the failing test**

```python
"""The Loki source, with the network injected out.

The parsers are tested against REAL log lines copied verbatim from the running crawler,
because a parser tested only against lines the test author invented is a parser tested
against its own assumptions.
"""
from django.test import TestCase

from ahmia.opsdata import crawler_panels, parse_logstats, parse_memusage

# Copied verbatim from `kubectl logs deploy/ahmia-crawler -c crawler`, 2026-12-16.
REAL_LOGSTATS = ("2026-12-16 23:58:44 [scrapy.extensions.logstats] INFO: "
                 "Crawled 24972 pages (at 61 pages/min), scraped 23259 items (at 60 items/min)")
REAL_MEMUSAGE = ("2026-12-16 23:57:29 [scrapy.extensions.memusage] INFO: "
                 "Peak memory usage is 1604MiB")


class ParserTests(TestCase):
    def test_parses_a_real_logstats_line(self):
        got = parse_logstats(REAL_LOGSTATS)
        self.assertEqual(got["pages"], 24972)
        self.assertEqual(got["pages_per_min"], 61)
        self.assertEqual(got["items"], 23259)
        self.assertEqual(got["items_per_min"], 60)

    def test_parses_a_real_memusage_line(self):
        self.assertEqual(parse_memusage(REAL_MEMUSAGE), 1604)

    def test_unrelated_line_parses_to_none_not_zero(self):
        """A non-matching line must be None. Returning 0 would render as 'crawling at 0
        pages/min' -- a confident claim the log never made."""
        self.assertIsNone(parse_logstats("2026-12-16 23:00:00 [ahmia.pipelines] INFO: indexed"))
        self.assertIsNone(parse_memusage("2026-12-16 23:00:00 [scrapy.core.scraper] INFO: x"))


class CrawlerPanelTests(TestCase):
    def test_rate_ok_from_a_real_line(self):
        p = crawler_panels(lambda q: [REAL_LOGSTATS] if "logstats" in q else [REAL_MEMUSAGE])
        self.assertEqual(p["crawl_rate"].state, "ok")
        self.assertEqual(p["crawl_rate"].value, 61)
        self.assertEqual(p["pages_total"].value, 24972)

    def test_no_logstats_in_window_is_idle_not_zero(self):
        """The crawler may legitimately have just started. 'No line yet' is not 'crawling
        at 0 pages per minute'."""
        p = crawler_panels(lambda q: [])
        self.assertEqual(p["crawl_rate"].state, "idle")
        self.assertIsNone(p["crawl_rate"].value)

    def test_loki_failure_errs_every_panel(self):
        def boom(q):
            raise ConnectionError("loki unreachable")
        p = crawler_panels(boom)
        for name, panel in p.items():
            self.assertTrue(panel.is_err, f"{name} should be err")
            self.assertIsNone(panel.value)

    def test_memory_warns_near_the_limit(self):
        """MEMUSAGE_WARNING_MB is 1792 and the hard limit 2304. The panel must go warn
        before the crawler's own guard fires, not after."""
        line = REAL_MEMUSAGE.replace("1604MiB", "1800MiB")
        p = crawler_panels(lambda q: [] if "logstats" in q else [line])
        self.assertEqual(p["memory"].state, "warn")

    def test_memory_errs_at_the_hard_limit(self):
        line = REAL_MEMUSAGE.replace("1604MiB", "2305MiB")
        p = crawler_panels(lambda q: [] if "logstats" in q else [line])
        self.assertEqual(p["memory"].state, "err")
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd site && python manage.py test ahmia.tests.test_ops_loki -v2`
Expected: FAIL — `ImportError: cannot import name 'parse_logstats'`.

- [ ] **Step 3: Implement the parsers and panels**

Append to `site/ahmia/opsdata.py`:

```python
import json
import re
import urllib.parse
import urllib.request

# Matched against lines Scrapy's own extensions emit. Anchored on the extension name so a
# line from another logger can never be read as crawl telemetry.
_LOGSTATS_RE = re.compile(
    r"\[scrapy\.extensions\.logstats\].*?Crawled (\d+) pages \(at (\d+) pages/min\), "
    r"scraped (\d+) items \(at (\d+) items/min\)"
)
_MEMUSAGE_RE = re.compile(r"\[scrapy\.extensions\.memusage\].*?Peak memory usage is (\d+)")

# Mirrors the crawler's own MEMUSAGE_WARNING_MB / MEMUSAGE_LIMIT_MB. The panel must warn
# BEFORE the crawler's guard kills the spider, so an operator sees it coming.
MEMORY_WARN_MB = 1792
MEMORY_LIMIT_MB = 2304


def parse_logstats(line):
    """Crawl counters from one LogStats line, or None if this is not one.

    None and not zero: a non-matching line means 'no measurement', and rendering that as
    0 would claim the crawler is doing nothing -- an assertion the log never made.
    """
    m = _LOGSTATS_RE.search(line or "")
    if not m:
        return None
    return {"pages": int(m.group(1)), "pages_per_min": int(m.group(2)),
            "items": int(m.group(3)), "items_per_min": int(m.group(4))}


def parse_memusage(line):
    m = _MEMUSAGE_RE.search(line or "")
    return int(m.group(1)) if m else None


def crawler_panels(fetch):
    """Crawl rate, totals and memory headroom, from the crawler's own log lines.

    This is the only source that answers 'is the crawler alive RIGHT NOW'. A document
    count cannot: it reports that something wrote to the index at some point.
    """
    keys = ("crawl_rate", "pages_total", "items_total", "memory")
    try:
        stats_lines = fetch('{app_kubernetes_io_name="ahmia-crawler"} |= "logstats"')
        mem_lines = fetch('{app_kubernetes_io_name="ahmia-crawler"} |= "memusage"')
    except Exception as exc:  # noqa: BLE001
        return {k: Panel.err("loki", exc) for k in keys}

    stats = next((s for s in (parse_logstats(l) for l in stats_lines) if s), None)
    mem = next((m for m in (parse_memusage(l) for l in mem_lines) if m is not None), None)

    if stats is None:
        rate = Panel.idle("no crawl statistics in window")
        pages = Panel.idle("no crawl statistics in window")
        items = Panel.idle("no crawl statistics in window")
    else:
        rate = (Panel.ok(stats["pages_per_min"], detail="pages/min")
                if stats["pages_per_min"] > 0
                else Panel.warn(0, "crawler running but fetching nothing"))
        pages = Panel.ok(stats["pages"], detail="pages this run")
        items = Panel.ok(stats["items"], detail="items this run")

    if mem is None:
        memory = Panel.idle("no memory reading in window")
    elif mem >= MEMORY_LIMIT_MB:
        memory = Panel.err("crawler memory", MemoryError())
    elif mem >= MEMORY_WARN_MB:
        memory = Panel.warn(mem, f"MiB, warning threshold {MEMORY_WARN_MB}")
    else:
        memory = Panel.ok(mem, detail=f"MiB of {MEMORY_LIMIT_MB} limit")

    return {"crawl_rate": rate, "pages_total": pages, "items_total": items, "memory": memory}


def loki_fetch(query, *, limit=5):
    """Run one LogQL query against Loki, server-side. Returns lines newest-first.

    SERVER-SIDE ONLY. The browser never contacts Loki: it is an internal service with no
    auth in front of it, and reaching it from a page would mean exposing it to the LAN to
    render a status panel. The query is built here from a fixed template -- no part of it
    comes from the request.
    """
    from django.conf import settings

    base = settings.LOKI_URL.rstrip("/")
    params = urllib.parse.urlencode({"query": query, "limit": limit, "direction": "backward"})
    req = urllib.request.Request(
        f"{base}/loki/api/v1/query_range?{params}",
        headers={"X-Scope-OrgID": "anonymous"},
    )
    with urllib.request.urlopen(req, timeout=5) as resp:
        payload = json.load(resp)
    lines = []
    for stream in payload.get("data", {}).get("result", []):
        for _ts, line in stream.get("values", []):
            lines.append(line)
    return lines
```

In `site/ahmia/settings.py`, directly after `OPS_CONSOLE_ENABLED`, add:

```python
# Loki, reached SERVER-SIDE only. Verified reachable from the site pod at this address;
# the gateway/read service names commonly used elsewhere do NOT resolve in this cluster.
LOKI_URL = config('LOKI_URL', default='http://loki.monitoring.svc.cluster.local:3100')
```

- [ ] **Step 4: Run test to verify it passes**

Run: `cd site && python manage.py test ahmia.tests.test_ops_loki -v2`
Expected: PASS — 8 tests.

- [ ] **Step 5: Prove the parsers are anchored**

Run each mutation, confirm RED, revert, confirm GREEN:

1. Remove `\[scrapy\.extensions\.logstats\].*?` from `_LOGSTATS_RE` → feed `crawler_panels` a line from a different logger containing the same words and confirm a test catches it. Add this test while doing so:

```python
    def test_a_lookalike_line_from_another_logger_is_not_telemetry(self):
        """Anchored on the extension name: an arbitrary log line that happens to quote
        this format -- an error message, an echo -- must not be read as a measurement."""
        fake = ("2026-12-16 23:58:44 [some.other.logger] INFO: saw 'Crawled 999 pages "
                "(at 999 pages/min), scraped 999 items (at 999 items/min)'")
        self.assertIsNone(parse_logstats(fake))
```

1. Change `return None` in `parse_logstats` to `return {"pages": 0, "pages_per_min": 0, "items": 0, "items_per_min": 0}` → `test_unrelated_line_parses_to_none_not_zero` and `test_no_logstats_in_window_is_idle_not_zero` must both go RED.

- [ ] **Step 6: Commit**

```bash
git add site/ahmia/opsdata.py site/ahmia/tests/test_ops_loki.py site/ahmia/settings.py
git commit -m "feat(ops): crawl rate and memory headroom from the crawler's own log

This is the only source that answers 'is the crawler alive right now'. A document
count cannot -- it says something wrote to the index at some point, which is a
different claim and will be read as if it were the same one.

Scrapy's LogStats extension was already emitting this once a minute and nobody was
reading it. The parsers are tested against lines copied VERBATIM from the running
crawler, because a parser tested only against invented lines is tested against its
own assumptions.

Both regexes are anchored on the emitting extension's name, so a line from another
logger that happens to quote the same format cannot be read as a measurement.

A non-matching line parses to None, never 0: 'no measurement' and 'crawling at
zero pages per minute' are different facts, and only one of them was observed.

Loki is queried SERVER-SIDE from a fixed template. It is an internal service with
no auth in front of it; reaching it from the page would mean exposing it to the
LAN to render a status panel."
```

---

### Task 5: The view, the template, and the route

**Files:**
- Create: `site/ahmia/opsviews.py`
- Create: `site/ahmia/templates/ops.html`
- Modify: `site/ahmia/urls.py`
- Create: `site/ahmia/tests/test_ops_view.py`

**Interfaces:**
- Consumes: `corpus_panels`, `crawler_panels`, `loki_fetch`, `Panel` from Tasks 2–4; `settings.OPS_CONSOLE_ENABLED` from Task 1.
- Produces: `opsviews.ops_console(request)` → `HttpResponse`; URL name `ops`.

- [ ] **Step 1: Write the failing test**

```python
"""The page itself: what it renders, and what must never appear in it."""
from django.test import TestCase, override_settings
from django.urls import reverse

from ahmia import opsdata

REAL_LOGSTATS = ("2026-12-16 23:58:44 [scrapy.extensions.logstats] INFO: "
                 "Crawled 24972 pages (at 61 pages/min), scraped 23259 items (at 60 items/min)")


class _FakeES:
    def search(self, **kwargs):
        return {"hits": {"total": {"value": 33402}},
                "aggregations": {"domains": {"value": 1204},
                                 "banned": {"buckets": [{"key": 1, "doc_count": 402}]},
                                 "ctypes": {"buckets": [{"key": "text/html", "doc_count": 33000}]},
                                 "newest": {"value_as_string": "2026-12-16T23:58:44Z"}}}


@override_settings(OPS_CONSOLE_ENABLED=True)
class OpsViewTests(TestCase):
    def setUp(self):
        self._es, self._fetch = opsdata.es_for_ops, opsdata.loki_fetch
        opsdata.es_for_ops = lambda: _FakeES()
        opsdata.loki_fetch = lambda q, **kw: [REAL_LOGSTATS]

    def tearDown(self):
        opsdata.es_for_ops, opsdata.loki_fetch = self._es, self._fetch

    def test_renders_when_enabled(self):
        r = self.client.get(reverse("ops"))
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "33402")

    def test_page_contains_no_script_tag(self):
        """D5: the browser never contacts a data source, so there is nothing to script."""
        self.assertNotContains(self.client.get(reverse("ops")), "<script")

    def test_page_leaks_no_datasource_hostname(self):
        """The page must not name Loki or Elasticsearch. Those addresses belong to the
        pod, not to anyone holding the rendered HTML."""
        body = self.client.get(reverse("ops")).content.decode()
        for needle in ("loki.monitoring", "9200", "elasticsearch", "X-Scope-OrgID"):
            self.assertNotIn(needle, body, f"{needle} must not appear in the page")

    def test_extends_the_fork_s_real_base_template(self):
        """There is no base.html in this fork -- every page extends core.html and fills
        the `body` block. Extending a template that does not exist fails at RENDER time,
        not at import, so only an actual request catches it."""
        self.assertTemplateUsed(self.client.get(reverse("ops")), "core.html")

    def test_broken_source_renders_err_and_no_zero(self):
        """Elasticsearch down: the page must say so, not quietly print 0 documents."""
        opsdata.es_for_ops = lambda: (_ for _ in ()).throw(ConnectionError("refused"))
        r = self.client.get(reverse("ops"))
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "ahmia-chip--err")
        self.assertNotContains(r, ">0<")
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd site && python manage.py test ahmia.tests.test_ops_view -v2`
Expected: FAIL — `NoReverseMatch: Reverse for 'ops' not found`.

- [ ] **Step 3: Write the view, template and route**

Add to `site/ahmia/opsdata.py`:

```python
def es_for_ops():
    """The console's Elasticsearch client. A function, not a module-level client, so a
    test can replace it without monkeypatching elasticsearch-py itself."""
    from django.conf import settings
    from elasticsearch import Elasticsearch

    return Elasticsearch(
        hosts=[settings.ELASTICSEARCH_SERVER],
        http_auth=(settings.ELASTICSEARCH_USERNAME, settings.ELASTICSEARCH_PASSWORD),
        ca_certs=settings.ELASTICSEARCH_CA_CERTS,
        verify_certs=settings.VERIFY_CERT,
        ssl_show_warn=settings.VERIFY_CERT,
        timeout=settings.ELASTICSEARCH_TIMEOUT,
    )
```

Create `site/ahmia/opsviews.py`:

```python
"""The operator console view. Reads three sources, renders HTML, returns.

Deliberately thin: every judgement about what a number MEANS lives in opsdata, where it
can be tested without a request, a template, or a client.
"""
from datetime import datetime, timezone

from django.shortcuts import render

from ahmia import opsdata


def ops_console(request):
    try:
        corpus = opsdata.corpus_panels(opsdata.es_for_ops())
    except Exception as exc:  # noqa: BLE001 -- building the client can fail too
        corpus = {k: opsdata.Panel.err("elasticsearch", exc)
                  for k in ("documents", "domains", "banned_ratio", "content_types", "freshness")}

    crawler = opsdata.crawler_panels(opsdata.loki_fetch)

    return render(request, "ops.html", {
        "corpus": corpus,
        "crawler": crawler,
        "rendered_at": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%SZ"),
    })
```

Create `site/ahmia/templates/ops.html`. It extends **`core.html`** and fills the **`body`** block — there is no `base.html` in this fork, and every existing page uses these names:

```html
{% extends "core.html" %}
{% block title %}crawler telemetry{% endblock %}
{% comment %}
Operator telemetry. Server-rendered in full: there is no script here and no datasource
address, because the browser never contacts Elasticsearch or Loki -- Django does, in the
pod, and sends only the result.

Panels render their own state class. A panel in the err state has NO value to print, so
a broken query cannot appear as a confident zero.
{% endcomment %}
{% block body %}
<div class="ahmia-panel">
  <div class="ahmia-panel__head">
    <span class="ahmia-eyebrow">corpus</span>
    <span class="ahmia-meta">rendered {{ rendered_at }}</span>
  </div>
  <div class="ahmia-kv">
    {% for key, p in corpus.items %}
      <div>
        <span class="{{ p.chip_class }}">{{ p.state }}</span>
        <span class="ahmia-eyebrow">{{ key }}</span>
        {% if p.is_err %}
          <span class="ahmia-kv__v ahmia-meta">{{ p.detail }}</span>
        {% elif p.value is None %}
          <span class="ahmia-kv__v ahmia-meta">{{ p.detail }}</span>
        {% else %}
          <span class="ahmia-kv__v ahmia-num">{{ p.value }}</span>
          {% if p.detail %}<span class="ahmia-meta">{{ p.detail }}</span>{% endif %}
        {% endif %}
        {% if p.as_of %}<span class="ahmia-meta">as of {{ p.as_of }}</span>{% endif %}
      </div>
    {% endfor %}
  </div>
</div>

<div class="ahmia-panel">
  <div class="ahmia-panel__head">
    <span class="ahmia-eyebrow">crawler</span>
    <span class="ahmia-meta">from the crawler's own log</span>
  </div>
  <div class="ahmia-kv">
    {% for key, p in crawler.items %}
      <div>
        <span class="{{ p.chip_class }}">{{ p.state }}</span>
        <span class="ahmia-eyebrow">{{ key }}</span>
        {% if p.is_err or p.value is None %}
          <span class="ahmia-kv__v ahmia-meta">{{ p.detail }}</span>
        {% else %}
          <span class="ahmia-kv__v ahmia-num">{{ p.value }}</span>
          {% if p.detail %}<span class="ahmia-meta">{{ p.detail }}</span>{% endif %}
        {% endif %}
      </div>
    {% endfor %}
  </div>
</div>
{% endblock %}
```

In `site/ahmia/urls.py`, add the import and the conditional registration:

```python
from django.conf import settings as _settings
from ahmia import opsviews as _opsviews

# FORK: registered ONLY when the flag is on. Checked here and not inside the view,
# because a view that exists and refuses is still a route -- the requirement is that the
# path does not exist at all, so a disabled console 404s like any unknown URL.
if _settings.OPS_CONSOLE_ENABLED:
    urlpatterns += [path('ops/', _opsviews.ops_console, name='ops')]
```

- [ ] **Step 4: Run test to verify it passes**

Run: `cd site && python manage.py test ahmia -v2`
Expected: PASS — all tests across the five test modules.

- [ ] **Step 5: Prove the leak guards can fail**

Run each mutation, confirm RED, revert, confirm GREEN, and record the output:

1. Add `<p>{{ settings.LOKI_URL }}</p>` to the template (with `django.template.context_processors.debug` not required — hardcode `http://loki.monitoring.svc.cluster.local:3100` instead) → `test_page_leaks_no_datasource_hostname` must go RED.
2. Add `<script>1</script>` to the template → `test_page_contains_no_script_tag` must go RED.

- [ ] **Step 6: Commit**

```bash
git add site/ahmia/opsviews.py site/ahmia/templates/ops.html site/ahmia/urls.py site/ahmia/opsdata.py site/ahmia/tests/test_ops_view.py
git commit -m "feat(ops): the telemetry page

A thin view over opsdata: every judgement about what a number MEANS lives in the
data layer, where it is testable without a request, a template or a client.

The route is registered only when OPS_CONSOLE_ENABLED is on, and the check is at
registration rather than inside the view -- a view that exists and refuses is
still a route, and the requirement is that the path is not there at all.

Two leak guards are tested rather than reviewed: the page must contain no <script>
and must not name Loki, Elasticsearch, a port or a tenant header. Those addresses
belong to the pod, not to anyone holding the rendered HTML.

A panel in the err state has no value to print, so an unreachable source renders
as an error chip and not as a confident zero."
```

---

### Task 6: Deploy, and verify in a browser

**Files:**
- Modify: `k8s/base/site.yaml` (env + image repin)
- Modify: `k8s/base/networkpolicy.yaml` (egress to Loki, if required)

**Interfaces:**
- Consumes: everything from Tasks 1–5.
- Produces: a live page at `https://ahmia.talos00/ops/`.

- [ ] **Step 1: Confirm the site pod can reach Loki before relying on it**

Run:
```bash
kubectl exec -n vpn deploy/ahmia-site -c site -- python3 -c "
import socket,sys
s=socket.socket(); s.settimeout(6)
s.connect((socket.gethostbyname('loki.monitoring.svc.cluster.local'),3100)); print('REACHABLE')"
```
Expected: `REACHABLE`. (Verified on 2026-12-16; re-confirm, because a NetworkPolicy change elsewhere can revoke it silently.)

If it fails, add an egress rule to `k8s/base/networkpolicy.yaml` allowing the site pod to reach namespace `monitoring` on TCP 3100, and say so in the report.

- [ ] **Step 2: Enable the flag in the manifest**

In `k8s/base/site.yaml`, in the `site` container's `env`, add:

```yaml
            # Opt IN to the operator telemetry layer. Default is False in settings.py, so
            # base Ahmia -- and anyone running this fork elsewhere -- gets upstream
            # behaviour with no route, no middleware and no attempt to reach Loki.
            - name: OPS_CONSOLE_ENABLED
              value: "true"
```

- [ ] **Step 3: Build, push, repin by the registry-served digest**

```bash
cd /Users/panda/catalyst-devspace/workspace/ahmia
docker build --platform=linux/amd64 -f images/site/Dockerfile -t registry.talos00/talos00-registry/ahmia-site:fork-ops .
docker push registry.talos00/talos00-registry/ahmia-site:fork-ops
docker buildx imagetools inspect registry.talos00/talos00-registry/ahmia-site:fork-ops | grep -i '^Digest'
```

Repin `image:` in `k8s/base/site.yaml` to `…:fork-ops@<that digest>`. Use the digest `imagetools inspect` reports — **not** the one `docker push` printed; they can differ, and the registry-served one is what the kubelet pulls.

- [ ] **Step 4: Commit, sync, and verify the gates on the live deployment**

```bash
git add k8s/base/site.yaml k8s/base/networkpolicy.yaml
git commit -m "feat(ops): enable the telemetry console on this deployment"
git push
```

Then, after ArgoCD syncs:

```bash
# the page renders
curl -ks -o /dev/null -w '%{http_code}\n' https://ahmia.talos00/ops/      # expect 200
# the onion gate holds — same path, onion Host header
kubectl exec -n vpn deploy/ahmia-crawler -c crawler -- python3 -c "
import urllib.request
r=urllib.request.Request('http://ahmia-site:80/ops/', headers={'Host':'qzvowhtanqgydserwphcenxcwe5hfvp22u6t4vqajcie4tlljssdu5ad.onion'})
try: print(urllib.request.urlopen(r,timeout=10).status)
except urllib.error.HTTPError as e: print('HTTP',e.code)"                  # expect HTTP 404
```

- [ ] **Step 5: Verify in a real browser — not curl**

curl and the Django test client verify a BACKEND, never a PAGE. This project has been bitten three times by exactly that gap: a Firefox-only CSS payload, an obfuscated JS redirect, and a multi-line template comment that rendered as visible text while the test client happily returned HTTP 200 and 97KB.

Open `https://ahmia.talos00/ops/` in a browser and confirm, by looking:
1. Every panel shows a state chip and a value or an explicit message — no bare zeros.
2. The four chip states are visually distinct (force one by scaling the crawler to 0 and reloading; `crawl_rate` must go `idle`, **not** `0`).
3. The browser console shows **no** network request to Loki or Elasticsearch — the Network tab should show only the page and its static assets.
4. Contrast is legible against the Catalyst skin.

Take a screenshot and reference it in the report.

- [ ] **Step 6: Commit the verification notes**

```bash
git add -A
git commit -m "docs(ops): record the live verification of the telemetry console"
git push
```

---

## Deliberately not built

- **Run history and live crawl progress** — the crawler records no run state: no job id, no start/end, no outcome. A table reading "no data" forever is worse than its absence.
- **Tor fleet health** (25 tor+privoxy pairs) — lives inside the crawler pod; reaching it needs a control path this scope refuses.
- **Any write path** — see the spec. Django's SQLite is mounted only in the site pod, so a settings form backed by the ORM would write where the crawler can never read. If that is built later, Elasticsearch is the channel, not the Django ORM.

---

## Outcome — 2026-12-17

**Delivered, then ported.** The console shipped at `/ops/` on 2026-12-16 and was the last
template still extending the pre-port `core.html`. On 2026-12-17 it was compiled onto
`catalyst_core.html` (`0d22bb9`), which is what finally allowed `core.html` and `styles.css`
to be deleted.

**Both gates survived the port and were re-proven, not assumed:** `OPS_CONSOLE_ENABLED` omits
the route at registration time, and `OnionHostMiddleware` swaps `request.urlconf` to
`urls_noops` on `.onion` hosts. `test_ops_gates.py` still asserts that `GET /ops/` over the
onion 404s with a byte-identical body and the same header set as any unknown path.

**One assertion in that suite did change**, and not because of the port: deleting the About
page removed the route its clearnet probe used, so the probe moved to `/legal/` and gained an
assertion that `/about/` really 404s over the onion — so the swap cannot hide a page that
came back.

**The console's own critique stands.** It answers "is the crawler alive", not "what is in the
corpus". The investigative surface is `TALOS-l36a`, deliberately sequenced after the safety
consolidation `TALOS-3267`.
