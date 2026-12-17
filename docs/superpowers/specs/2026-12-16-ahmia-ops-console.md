# Ahmia crawler telemetry console — design spec

**Status:** accepted 2026-12-16. Supersedes the first draft of this file, which was wrong
in two ways: it assumed the only data source was Elasticsearch, and it was written before a
four-lens design review. Every number below was queried against the live cluster.

## Problem

The crawler is legible only to someone willing to tail a pod log and hand-write
Elasticsearch queries. That is not a hypothetical cost — while writing this spec, reading
the crawler log with `kubectl logs --tail` produced a confidently wrong diagnosis that
Scrapy emitted no telemetry at all. It had been emitting it once a minute the entire time.

## Scope: telemetry only, no command surface

An earlier revision scoped a configuration-editing surface. **Dropped deliberately**, and
the reason is worth keeping because it is not squeamishness:

- The Django app stores its state in **SQLite on a volume mounted only in the site pod**
  (`DB_PATH=/data/onionAddDatabase`). The crawler runs in a different pod and cannot read
  that file. A settings form backed by the Django ORM would write somewhere Scrapy can
  never look — a UI that lies with confidence, which is worse than no UI.
- The crawler reads its settings from environment at process start. Nothing carries a
  web-side value across the pod boundary today.

If that surface is ever built, the channel already exists and should be used:
**Elasticsearch**, which both pods already reach with credentials already wired
(`crawler/ahmia/ahmia/pipelines.py:39`). Not the Django ORM.

## The three data sources — MEASURED

### 1. Elasticsearch — corpus shape

```
index onions-2026-12   33,402 docs   467mb   (growing ~300 docs/min)
fields: content(text) content_type(keyword) domain(keyword) h1(text)
        is_banned(boolean) meta(text) title(text) updated_on(date) url(text)
```

`domain` and `content_type` being `keyword` is what makes `terms`/`cardinality` legal;
`updated_on` being `date` is what makes a histogram legal. On a `text` field they would
fail or silently mislead.

### 2. The crawler log — crawl rate and liveness

Scrapy's LogStats extension is **already enabled and already producing**, once a minute:

```
[scrapy.extensions.logstats] INFO: Crawled 24972 pages (at 61 pages/min),
                                   scraped 23259 items (at 60 items/min)
```

This matters more than it sounds: it answers "is the crawler alive *right now*" — which a
document count structurally cannot.

### 3. Memory headroom — the one resource that has threatened this pod

```
[scrapy.extensions.memusage] INFO: Peak memory usage is 1608
warning 1792MiB   hard limit 2304MiB
```

## Decisions

### D1. Count is not health

A document count, or `max(updated_on)`, means *something wrote to ES at some point*. It
does not mean the crawler is running, and it will be read as if it does. Liveness comes
from the crawl-rate source, and any corpus panel that could be mistaken for liveness
carries an explicit freshness state.

### D2. `idle` and `broken` must never look alike

The four-state chip (`ok`/`warn`/`err`/`idle`) is necessary but insufficient on its own: a
query that returned zero rows legitimately and a query that failed must render differently.
A confident `0` from a broken query is the defect class this repo keeps hitting.

### D3. Fail visible, never silent

If a data source is unreachable the panel renders an explicit error state naming the
source — never a zero, never a blank. This is a monitoring surface; the one thing it must
not do is lie about being fine.

### D4. Not reachable over the onion

The hidden service exists to serve public search. Enforced in middleware on the `Host`
header, returning **404 not 403** — a 403 confirms the path exists. Not enforced in a
template, and not by obscurity of the URL.

### D5. The browser never talks to a data source

Every byte the browser receives comes from Django. Django is the only thing that speaks to
Elasticsearch or Loki, server-side, and renders the result into HTML before it leaves the
pod. There is no client-side fetch, no proxy endpoint that forwards a user-supplied query,
and no datasource URL in the page.

This is not a styling preference, and it is not merely a consequence of "no JavaScript":

- **Credentials stay in the pod.** Elasticsearch here uses HTTP basic auth. Any
  browser-side call would mean either shipping those credentials to the browser or building
  an open proxy in front of a store that holds the full crawled corpus.
- **The blast radius stays one pod.** Only `ahmia-site` needs egress to
  `loki.monitoring.svc:3100` and to Elasticsearch. If the browser called them, they would
  have to be reachable from the LAN — turning two internal stores into exposed services to
  render a status page.
- **The query surface stays closed.** A forwarding endpoint that accepts a LogQL or
  Elasticsearch query from the client is a query-injection surface over the index and the
  cluster's logs. The server builds every query from fixed templates; the client cannot
  influence one.

Enforced by tests, not by reviewer vigilance: the rendered page must contain no datasource
hostname, no `loki`/`elasticsearch` URL, no port and no tenant header.

**Refined 2026-12-17, because the original wording was impossible.** This section first said
the page must contain no `<script>` at all. It cannot: `core.html` is the whole site's
shared layout and loads jQuery for every page, the ops console included. That script is
**self-hosted through `{% static %}`**, not a CDN, so it makes no external request and
contacts no data source — D5's actual requirement is intact. The testable form is therefore
narrower and true: **`ops.html` itself introduces no `<script>`**, asserted against the
template's own source rather than the rendered page. A constraint stated so broadly that no
implementation can satisfy it gets quietly dropped, which is worse than a narrower one that
is actually checked.

### D6. Every panel states its own staleness

Each panel renders the timestamp of the data behind it. A dashboard silently showing
yesterday's number is the failure this is meant to prevent, not reproduce.

### D7. Feature-flagged, default OFF — base Ahmia must run without any of it

A single setting, `OPS_CONSOLE_ENABLED` (env, default `False`), gates the entire layer. With
it unset — which is the default and therefore the state any fresh deployment starts in —
Ahmia is upstream Ahmia: the route does not exist, the middleware is not installed, no
Elasticsearch aggregation runs, and nothing attempts to reach Loki.

Three reasons this is a requirement rather than a nicety:

- **The fork stays close to upstream.** Every fork pays a merge tax. A layer that is inert
  by default is a layer that cannot break an upstream rebase, and one that can be deleted
  in a single commit if it stops earning its keep.
- **The dependencies are not universal.** Loki is this cluster's choice. Someone running
  this fork elsewhere — or running it before the monitoring stack exists — must get a
  working search engine, not a stack trace from a telemetry panel they never asked for.
- **Off must mean ABSENT, not empty.** A disabled console returns **404**, the same as the
  onion-host rule, and for the same reason: an empty-but-present page advertises a feature
  and invites someone to find the switch. There is no "enabled but showing nothing" state.

The flag is checked where the URL is registered, not inside the view. A view that exists
and refuses is still a route; the requirement is that the route is not there at all.

## The refusal list — named, so each is a decision on record

| refused | why |
|---|---|
| Run history | The crawler records no run state. No job id, no start/end, no outcome. |
| Live crawl progress (% complete) | Same absence. A continuous crawl has no denominator. |
| Tor fleet health (25 tor+privoxy pairs) | Lives inside the crawler pod; reaching it needs a control path this scope refuses. |
| Per-domain crawl success/failure | Not recorded; `is_banned` is a filter verdict, not a fetch outcome. |

## Out of scope

Any write path. Authentication (Authentik already fronts `ahmia.talos00`). The Grafana
dashboard covering the onion *services* — this is about the crawler and its index.
