# analytics — shared HTML-injection middlewares

> **Plausible was removed from this cluster entirely on 2026-12-04.** This directory used to
> be "central Plausible injection" (`TALOS-4gg`). The Plausible stack itself
> (`applications/crossplane-demo/plausible/`), its apex inject middleware
> (`analytics-inject-knowledgedump`), its opt-in chain (`analytics`), its CSP widener
> (`analytics-csp`) and the Analytics Ops Grafana dashboard are all gone. What survives here
> is the body-rewrite plumbing that **HyperDX RUM** depends on — a different system, see
> `infrastructure/base/monitoring/v2-otel/hyperdx-rum/`.

## TL;DR

Two things live here now:

| Middleware | Role |
|---|---|
| `strip-accept-encoding` | forces `Accept-Encoding: identity` so a body-rewrite plugin sees plaintext HTML (it cannot rewrite gzip/br). Shared by **three** chains: the two below **and** `catalyst-nav-rum-grafana` in ns `monitoring`. |
| `analytics-inject-boomtime` / `analytics-boomtime` | injects the **HyperDX RUM loader** into `boomtime.knowledgedump.space`. No Plausible. |
| `analytics-inject-amber` / `analytics-amber` | injects the **HyperDX RUM loader** into `amberdark.net`. No Plausible. |

## The names are deliberately wrong

`analytics-*` no longer injects anything analytics-related. The names stay because the two
**chain** names are referenced by `IngressRoute`s in **other repositories**:

| Chain | Referenced from |
|---|---|
| `analytics-boomtime` | boomtime repo — `k8s/overlays/talos00-knowledgedump/ingressroute.yaml` (2 routes) |
| `analytics-amber` | amberdark repo — `k8s/cluster/ingressroute.yaml` (2 routes) |

An `IngressRoute` referencing a middleware that does not exist is a **hard 500 on that
route**, so a rename is a two-repo change with a broken window between the two merges.

## Gotchas that are still live

- **Never chain two `rewriteBody` middlewares.** It is a documented *silent* failure here:
  the second one's regex may never match and nothing reports it. Both middlewares above
  used to emit the Plausible tag *and* the RUM tag from a single `rewrites` entry for that
  reason. With only the RUM tag left, do **not** add a second body rewriter to either chain
  — anything else those apps need injected goes into the existing replacement string.
- **Traefik plugins** are Yaegi-loaded from GitHub at pod startup, so a rollout needs egress
  to github.com. `rewriteBody` (packruler/rewrite-body v1.2.0) is what these use; it is
  declared in `infrastructure/base/traefik/helmrelease.yaml` and shared with themepark/nav.
  The `rewriteHeaders` plugin is still declared there too — `analytics-csp` was deleted, but
  themepark's per-app CSP middlewares use the same plugin.
- **Follow-up (not done):** with Plausible gone, neither boomtime nor amberdark has a
  pre-existing body rewriter, so by the rule at the top of
  `monitoring/v2-otel/hyperdx-rum/middlewares.yaml` both RUM tags now belong in *that* file.
  That move is the cross-repo rename above; do it deliberately.

---

## Related Issues

- TALOS-4gg — Plausible provisioning + analytics strategy (**retired**; this directory is its
  only surviving artifact, and only because RUM reuses the plumbing)
- TALOS-9bv — "wire up a real Google Analytics use case": the GA dual-tag drop-in template
  that used to sit in `sites-middlewares.yaml` is **removed**, because every object it
  referenced (`analytics-csp`, the site registry's `ga` field, the stats exporter's
  `analytics_provider_sites` metric) was deleted with Plausible. It now starts from scratch.
