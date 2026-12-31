# logAIrr error-bucket tracking — 2026-12-29

Working doc for the error-reduction epic. Every bucket logAIrr's census
surfaces, enumerated, with an owner, a status, and room for the
investigation result.

## Method

Source is ClickHouse `default.otel_logs` (the log store — Loki and Tempo
were removed), severity in `error|fatal|critical`, matching logAIrr's own
`spec.source.errorSeverities`. **Window: 7 days to 2026-12-29 17:10 UTC**,
with a 24h column so a bucket fixed mid-window is visible as a falling
number rather than a flat total.

`sigs` = distinct normalised bodies (hex/number runs collapsed). A high
sig count with low volume is usually *per-entity* noise (one signature per
URL or image), not many distinct faults.

> **Read the 7d column with care.** Six buckets were fixed or downgraded
> ON 2026-12-29, so their 7d totals are mostly pre-fix history. The 24h
> column is the honest current rate, and even that still contains pre-fix
> hours. Re-measure after 2026-12-30 before judging any of them.

**Totals: 1,230,853 errors / 7d, 244,646 / 24h, across 101 services.**

## Priority tiers

| Tier | Threshold (7d) | Count |
|---|---|---|
| P1 | >= 50,000 | 8 |
| P2 | 10,000-49,999 | 6 |
| P3 | 1,000-9,999 | 17 |
| P4 | < 1,000 | 70 |

## Buckets

| # | Tier | Service | 7d | 24h | sigs | %7d | Status / notes | Agent | Finding |
|---|---|---|---:|---:|---:|---:|---|---|---|
| 1 | P1 | `version-checker` | 251,113 | 17,850 | 4,048 | 20.4% | PARTLY FIXED today (8h cache; Zot DNS+anonymous read). 7d is pre-fix. 4,048 sigs = per-image. | | |
| 2 | P1 | `dagster` | 241,162 | 55,896 | 12 | 19.6% | FIXED today (workspace load_from: [] — 4,080/hr -> 0). 7d figure is pre-fix history. | | |
| 3 | P1 | `fchat-postgres` | 142,612 | 12,461 | 24 | 11.6% | FIXED today (diverged replica re-cloned; 3/3 streaming). 7d is pre-fix history. | | |
| 4 | P1 | `kernel-capture` | 104,137 | 104,135 | 92 | 8.5% | ARTEFACT — 104,134 of these landed in ONE hour (07:00 2026-12-29) when the alloy-node -> alloy-hostlogs rename recreated the DaemonSet with no position file and it re-read the whole backlog. One-time replay, self-inflicted, not an ongoing fault. | | |
| 5 | P1 | `kube-apiserver` | 95,480 | 9,684 | 45 | 7.8% |  | | |
| 6 | P1 | `sabnzbd` | 84,190 | 10,843 | 1 | 6.8% | DOWNGRADED today to warn (CPython GC deallocator). | | |
| 7 | P1 | `goblin-crawler` | 70,140 | 8,592 | 15,409 | 5.7% | PARTLY FIXED today (scrapy INFO promotion; noise downgrade). 15,409 sigs = per-.onion URL. | | |
| 8 | P1 | `cowrie` | 52,656 | 6,454 | 22 | 4.3% | DOWNGRADED today to warn (honeypot transport tracebacks). | | |
| 9 | P2 | `blackbox-exporter` | 46,466 | 2,909 | 24 | 3.8% |  | | |
| 10 | P2 | `kometa` | 18,244 | 2,566 | 92 | 1.5% |  | | |
| 11 | P2 | `argocd-notifications-controller` | 18,038 | 3,040 | 2 | 1.5% |  | | |
| 12 | P2 | `mimir` | 17,890 | 1,456 | 3 | 1.5% |  | | |
| 13 | P2 | `traefik` | 14,895 | 1,234 | 7 | 1.2% | PARTLY FIXED today (logAIrr middleware typo -> 0). | | |
| 14 | P2 | `zot` | 10,703 | 1,452 | 9 | 0.9% | Likely improves after the anonymousPolicy fix today — re-measure. | | |
| 15 | P3 | `kube-controller-manager` | 5,804 | 470 | 61 | 0.5% |  | | |
| 16 | P3 | `tubesync` | 5,650 | 400 | 124 | 0.5% |  | | |
| 17 | P3 | `loki` | 5,074 | 295 | 7 | 0.4% |  | | |
| 18 | P3 | `grafana-operator` | 4,993 | 0 | 11 | 0.4% |  | | |
| 19 | P3 | `stash` | 4,590 | 289 | 2 | 0.4% |  | | |
| 20 | P3 | `aws-inventory-exporter` | 4,159 | 1,952 | 2 | 0.3% |  | | |
| 21 | P3 | `unifi-port-forward` | 3,985 | 0 | 4 | 0.3% |  | | |
| 22 | P3 | `kyverno-background-controller` | 3,561 | 338 | 1 | 0.3% |  | | |
| 23 | P3 | `external-secrets` | 3,256 | 206 | 1 | 0.3% |  | | |
| 24 | P3 | `seerr` | 2,898 | 314 | 21 | 0.2% |  | | |
| 25 | P3 | `cainjector` | 2,447 | 170 | 2 | 0.2% |  | | |
| 26 | P3 | `tdarr-exporter` | 1,992 | 150 | 3 | 0.2% |  | | |
| 27 | P3 | `alertmanager-discord` | 1,722 | 107 | 10 | 0.1% |  | | |
| 28 | P3 | `alloy` | 1,405 | 55 | 9 | 0.1% |  | | |
| 29 | P3 | `qbittorrent` | 1,295 | 77 | 10 | 0.1% |  | | |
| 30 | P3 | `helm-controller` | 1,189 | 92 | 1 | 0.1% |  | | |
| 31 | P3 | `notification-controller` | 1,104 | 638 | 1 | 0.1% |  | | |
| 32 | P4 | `beelzebub` | 820 | 38 | 1 | 0.1% |  | | |
| 33 | P4 | `postgresql` | 703 | 51 | 4 | 0.1% |  | | |
| 34 | P4 | `jellyfin` | 676 | 40 | 9 | 0.1% |  | | |
| 35 | P4 | `falco` | 629 | 42 | 32 | 0.1% |  | | |
| 36 | P4 | `radarr` | 429 | 42 | 78 | 0.0% |  | | |
| 37 | P4 | `sonarr` | 370 | 27 | 21 | 0.0% |  | | |
| 38 | P4 | `forgejo-runner` | 350 | 2 | 7 | 0.0% |  | | |
| 39 | P4 | `litellm` | 338 | 23 | 3 | 0.0% |  | | |
| 40 | P4 | `kustomize-controller` | 337 | 5 | 2 | 0.0% |  | | |
| 41 | P4 | `whisparr-eros` | 337 | 21 | 10 | 0.0% |  | | |
| 42 | P4 | `mc` | 329 | 49 | 1 | 0.0% |  | | |
| 43 | P4 | `crowdsec-appsec` | 300 | 12 | 2 | 0.0% |  | | |
| 44 | P4 | `tdarr-worker` | 300 | 20 | 1 | 0.0% |  | | |
| 45 | P4 | `prowlarr` | 193 | 12 | 4 | 0.0% |  | | |
| 46 | P4 | `cloudnative-pg` | 187 | 22 | 4 | 0.0% |  | | |
| 47 | P4 | `stash-box` | 124 | 6 | 2 | 0.0% |  | | |
| 48 | P4 | `whisparr-database` | 113 | 5 | 2 | 0.0% |  | | |
| 49 | P4 | `coredns` | 113 | 0 | 26 | 0.0% |  | | |
| 50 | P4 | `pihole` | 90 | 5 | 2 | 0.0% |  | | |
| 51 | P4 | `boomtime-postgres` | 88 | 2 | 1 | 0.0% |  | | |
| 52 | P4 | `arr-postgres` | 87 | 6 | 3 | 0.0% |  | | |
| 53 | P4 | `homeassistant-postgres` | 81 | 8 | 2 | 0.0% |  | | |
| 54 | P4 | `forgejo` | 66 | 9 | 3 | 0.0% |  | | |
| 55 | P4 | `guacamole-postgres` | 56 | 2 | 2 | 0.0% |  | | |
| 56 | P4 | `linkwarden-postgres` | 56 | 0 | 1 | 0.0% |  | | |
| 57 | P4 | `scene-engine` | 55 | 4 | 1 | 0.0% |  | | |
| 58 | P4 | `postgres-knowledge` | 50 | 5 | 2 | 0.0% |  | | |
| 59 | P4 | `wedge-buster` | 50 | 0 | 3 | 0.0% |  | | |
| 60 | P4 | `dagster-postgres` | 49 | 3 | 2 | 0.0% |  | | |
| 61 | P4 | `kube-scheduler` | 49 | 3 | 1 | 0.0% |  | | |
| 62 | P4 | `tor-browser` | 47 | 10 | 2 | 0.0% |  | | |
| 63 | P4 | `grafana` | 46 | 3 | 8 | 0.0% |  | | |
| 64 | P4 | `linkwarden` | 46 | 0 | 6 | 0.0% |  | | |
| 65 | P4 | `altinity-clickhouse-operator` | 38 | 8 | 3 | 0.0% |  | | |
| 66 | P4 | `kavita` | 33 | 3 | 3 | 0.0% |  | | |
| 67 | P4 | `virt-handler` | 31 | 1 | 2 | 0.0% |  | | |
| 68 | P4 | `source-controller` | 29 | 5 | 2 | 0.0% |  | | |
| 69 | P4 | `kyverno-reports-controller` | 27 | 4 | 2 | 0.0% |  | | |
| 70 | P4 | `argocd-repo-server` | 27 | 2 | 1 | 0.0% |  | | |
| 71 | P4 | `crowdsec-agent` | 24 | 0 | 3 | 0.0% |  | | |
| 72 | P4 | `clickhouse-hyperdx-logs` | 24 | 0 | 5 | 0.0% |  | | |
| 73 | P4 | `onepassword-connect` | 23 | 5 | 2 | 0.0% |  | | |
| 74 | P4 | `manyfold-postgres` | 18 | 1 | 1 | 0.0% |  | | |
| 75 | P4 | `local-path-provisioner` | 18 | 3 | 6 | 0.0% |  | | |
| 76 | P4 | `virt-controller` | 16 | 1 | 2 | 0.0% |  | | |
| 77 | P4 | `argocd-application-controller` | 15 | 2 | 4 | 0.0% |  | | |
| 78 | P4 | `velero` | 14 | 0 | 5 | 0.0% |  | | |
| 79 | P4 | `scrypted` | 12 | 2 | 6 | 0.0% |  | | |
| 80 | P4 | `argocd-image-updater` | 11 | 2 | 6 | 0.0% |  | | |
| 81 | P4 | `virt-api` | 10 | 1 | 2 | 0.0% |  | | |
| 82 | P4 | `external-dns-cf-exporter` | 10 | 0 | 3 | 0.0% |  | | |
| 83 | P4 | `fchat-bouncer` | 7 | 0 | 4 | 0.0% |  | | |
| 84 | P4 | `pg` | 6 | 0 | 5 | 0.0% |  | | |
| 85 | P4 | `storyteller` | 6 | 0 | 1 | 0.0% |  | | |
| 86 | P4 | `tautulli` | 6 | 0 | 2 | 0.0% |  | | |
| 87 | P4 | `kyverno-admission-controller` | 5 | 0 | 1 | 0.0% |  | | |
| 88 | P4 | `crowdsec-lapi` | 5 | 0 | 4 | 0.0% |  | | |
| 89 | P4 | `protonvpn-cert-manager` | 4 | 0 | 3 | 0.0% |  | | |
| 90 | P4 | `plex` | 3 | 0 | 2 | 0.0% |  | | |
| 91 | P4 | `stash-ai` | 3 | 0 | 1 | 0.0% |  | | |
| 92 | P4 | `argocd-server` | 2 | 0 | 2 | 0.0% |  | | |
| 93 | P4 | `talos00-outpost` | 2 | 0 | 2 | 0.0% |  | | |
| 94 | P4 | `youtarr` | 2 | 2 | 2 | 0.0% |  | | |
| 95 | P4 | `containerized-data-importer` | 2 | 0 | 1 | 0.0% |  | | |
| 96 | P4 | `cilium-operator` | 1 | 1 | 1 | 0.0% |  | | |
| 97 | P4 | `amberdark-outpost` | 1 | 0 | 1 | 0.0% |  | | |
| 98 | P4 | `logairr` | 1 | 1 | 1 | 0.0% |  | | |
| 99 | P4 | `goblin-index-bootstrap` | 1 | 0 | 1 | 0.0% |  | | |
| 100 | P4 | `pod-cleanup` | 1 | 0 | 1 | 0.0% |  | | |
| 101 | P4 | `cdi-operator` | 1 | 0 | 1 | 0.0% |  | | |

## Swarm plan

1. **Investigate** — one subagent per P1/P2 bucket. Each returns: root cause,
   whether it is signal or noise, the smallest correct fix, which repo it
   lives in, and any question that blocks it. Findings land in the table.
2. **Trim** — P3/P4 are 63 services totalling a small share of volume. Batch
   them by *shape* (CNPG exporter chatter, arr-stack, Flux controllers)
   rather than one agent each.
3. **Swarm** — once findings are in, one epic with a child per confirmed
   fix, grouped by repo so each PR is self-contained.

## Standing rules for this epic

- **Noise gets silenced at the right layer, not deleted.** A honeypot's
  tracebacks are the service working; downgrade severity, keep the line.
- **Never trust a schedule, a phase, or a Ready badge** — only a measured
  count before and after. Several 'fixes' today looked applied and were not.
- **State the window on every number.** A count with no window is noise.
- **Fix the cause, not the symptom.** The Zot work this week was three
  layers of workaround over one wrong config key.

## Log

- **2026-12-29** — doc created. Census: 1,230,853/7d over 101 services.
  Fixed earlier same day: dagster, fchat-postgres, logAIrr ingress typo,
  version-checker cache + Zot DNS/anonymous-read, cowrie/sabnzbd/goblin
  severity. Measured 64,737 -> 18,313 (-72%) across matched 8h windows.
  Self-inflicted: the kernel-capture row is a one-time replay caused by the
  alloy DaemonSet rename.

## Session state — 2026-12-29 (written before a context compaction)

Durable record so this survives losing the conversation. Nothing below is in
anyone's head; every claim has a commit or a measurement.

### Landed and VERIFIED today

| Fix | Commit | Verification |
|---|---|---|
| dagster — `load_from: []`, all 4 code locations were 0/0 | `089afa0` (catalyst-data, main) | 4,080/hr -> **0**, measured post-restart |
| fchat-postgres — re-cloned diverged replica | (cluster op, no commit) | **3/3**, both replicas `streaming` from the primary |
| logAIrr ingress — `redirect-to-https` -> `redirect-https` | `d823657` (logAIrr repo) | traefik errors 684 -> **0** in matched 8h windows |
| Alloy — python/scrapy level parsing before the exception rule | `08713bd1` | 5 rules live in `cm/alloy` |
| version-checker — image cache 30m -> 8h | `458c3fad` | live arg confirmed, pod rolled |
| Storage dashboard — 4 panels retargeted, 2 retitled | `53671087` | `kubelet_volume_stats_*` proven to report the BACKING FS: 93 series, only 11 distinct values |
| node-exporter — duplicate `prometheus.io/scrape` | `d5554d4a` | release had been stuck **16 days** on chart 4.56.1; now upgrades |
| mountstats enabled, then cardinality-bounded | `383975e1`, `ef9694d3` | 47,937 series measured (15x my estimate); 6 of 8 op families dropped at scrape |
| Noise downgrades — sabnzbd / cowrie / goblin-crawler | `383975e1` | coverage 1439/1439, 918/918, 1578/1578 over 3h |
| Alloy rename `alloy-node` -> `alloy-hostlogs` + annotations | `9a0d3f7f` | 5/5 pods 2/2, tailing host files again |
| **Zot — `anonymousPolicy` added** (was only `defaultPolicy`) | `c73b0a3c` | unauthenticated `/v2/`, tags, manifests all **200** |
| **CoreDNS — `registry.talos00` rewrite -> Traefik** | `64cf47a5` | resolves to 10.103.83.240; http+https both 200 |
| version-checker — removed hostAliases/creds/selfhosted entry | `64cf47a5`, `e0091f47` | zot tag-fetch failures 22,609/7d -> **0**; mis-routed `client=selfhosted` 339 -> **0** |

Measured effect of the first wave: **64,737 -> 18,313 errors (-72%)** across
matched 8h windows.

### Agents in flight when this was written

Five investigate-only subagents. Results were NOT yet received; fold each into
the Finding column when they land.

1. `kube-apiserver` (95,480/7d) — test whether these were downstream of the
   broken CNPG replica rather than an apiserver fault (they fell 32% when
   fchat-postgres was repaired, untouched).
2. `blackbox-exporter` (46,466) — real breakage vs. auth-gated targets that are
   SUPPOSED to return non-2xx to an unauthenticated prober.
3. Observability self-noise — mimir, loki, alloy, grafana-operator,
   alertmanager-discord. Two anomalies to resolve: **loki still logs 5,074
   errors despite being removed as the log store**, and **grafana-operator went
   to exactly 0 in 24h**.
4. Apps — kometa, argocd-notifications-controller, tubesync, stash, seerr,
   aws-inventory-exporter, unifi-port-forward (0 in 24h).
5. Controllers + the long tail, grouped by shape.

### Outstanding / UNVERIFIED

- **storage-io-churn dashboard — never started.** PromQL is designed; intended
  as a section in `central-cluster-storage` (folder `ops-storage`). mountstats
  data now exists to feed its best panel.
- **Zot consumer cleanup.** With anonymous read working, `argocd/zot-secret`
  and `argocd-image-updater-system/zot-secret` are read-only and should be
  removable; `forgejo-runner/zot-dockerconfig` (push) and
  `registry/zot-secrets` (htpasswd source) stay. **4 -> 2.** Verify each
  consumer still works BEFORE deleting.
- **version-checker fork.** Upstream shipped **v0.12.0** (2026-11-17); we run a
  v0.11.0 fork. `scratchpad/version-checker-v0.11.0.patch` is MISSING from the
  repo, so the fork is unreproducible and cannot be diffed against upstream.
  Reconstruct the patch before deciding to rebase or drop.
- **Grafana MCP tools are broken** — `refusing cross-origin redirect
  (http://grafana.talos00 -> https://grafana.talos00)`. The MCP server's
  GRAFANA_URL needs the `https://` scheme. Workaround: port-forward
  `svc/mimir-query-frontend` and query with header `X-Scope-OrgID: anonymous`.
- **Re-measure everything after 2026-12-30.** Most 7d numbers in the table
  above still carry pre-fix history.

### Hard-won facts worth not rediscovering

- `kubelet_volume_stats_*` reports the **backing filesystem**, never the PVC.
  Per-PVC used-bytes does not exist in this cluster.
- The log store is **ClickHouse**, not Loki. Query:
  `kubectl -n monitoring exec chi-hyperdx-logs-logs-0-0-0 -- clickhouse-client -q "<SQL>"`,
  table `default.otel_logs`.
- Flux `Ready=True` on a parent Kustomization says nothing about a child:
  version-checker has its OWN Kustomization, and the Alloy severity rules live
  in the `alloy` release, NOT `alloy-hostlogs`. Both cost real time today.
- A HelmRelease can sit `Released=False` for weeks while its workload stays
  happily Ready on the OLD release. Check `lastAttemptedRevision` vs history.

## Agent findings — round 1 (4 of 5 reported)

### INCIDENT: I caused a metrics outage fixing the DNS bucket

The CoreDNS rewrite in `64cf47a5` (17:02 UTC) **wedged `mimir-gateway` for ~23
minutes** and Alloy dropped metrics the whole time. Not the rewrite itself —
the **pod replacement**. CoreDNS has a `reload` plugin but the pods were
replaced (both started 17:03-17:04, restartCount 0), so the old pod IPs died.
`mimir-gateway`'s nginx holds `resolver kube-dns.kube-system.svc...` resolved
**once at pod start, 15 days ago**, and all 14 `proxy_pass` directives use
runtime variables — so every route broke at once. `nslookup` from that same pod
worked fine (fresh socket), which is exactly why normal probing cannot see it.

Observed `499` on every POST; fixed by `kubectl delete pod`; verified 0
`Dropping data` lines in 60s and `count(up)` live again.

**The durable fix is already in git and has NEVER applied.** `mimir/helmrelease.yaml:340`
sets `resolver: "10.96.0.10"` under a top-level `nginx:` key that chart 6.0.0
REMOVED (we run 6.2.3) — the file's own comment calls it a DEAD BLOCK, verified
2026-08-24, and defers the move because it "changes live gateway behaviour for
the whole metrics write path". That deferred decision came due today. Correct
key is `gateway.nginx.config.resolver`.

**Generalise:** anything holding a long-lived resolver socket breaks when
CoreDNS pods are replaced. Prefer a reload over a restart, and find out why a
ConfigMap-only edit replaced the pods at all.

### kube-apiserver — 95,515/7d — MY HYPOTHESIS WAS WRONG

I briefed the agent to test whether these were downstream of the broken CNPG
replica, because they fell ~32% when fchat-postgres was repaired. **Refuted.**
That 32% was an artifact of a 02:00 spike (1,212) sitting inside the pre-repair
window. Post-repair is **374/hr — identical to the prior day's 374/hr
baseline**. The repair removed a real operator hot loop (3,195 lines at 06:00
-> 0 from 08:00) and left the apiserver bucket untouched.

**Real root cause: talos00's etcd member has a catastrophic disk-latency tail.**

| member | backend_commit p999 | wal_fsync >64ms | slow_apply_total |
|---|---|---:|---:|
| **talos00** | **1.024 s** | **129,831** | **566,442** |
| talos01 (leader) | 0.008 s | 19 | 1,572 |
| talos03 | 0.008 s | 216 | 32 |

128x worse at p999, 360x the leader's slow applies. Peer RTT is clean, so not
network — talos00 is the Synology VMM guest and its etcd sits on virtualised
NAS storage that also serves all cluster NFS. The CNPG instance manager issues
~2 uncached `GET clusters` /s with a ~500ms deadline (failure latency p50
0.504s, max 0.548s = a hard cancellation boundary; `apiserver.latency/etcd`
498ms of a 503ms total, APF queue wait 61us so NOT contention). It is a
high-rate probe of a degraded member, not a fault of its own.

Also: the 95,515 headline is **~5x log amplification** — `writers.go:123` and
`:136` are EXACTLY equal at 18,715 each, proving one event emits 4-5 lines.
True failure count is ~19-20k, i.e. 0.88% of CNPG cluster GETs.

Quieter victims of the same tail on talos00: 976 `pods PATCH` 504s, 329
`secrets GET`, and dry-run APPLY 504s that are **Flux/ArgoCD diff operations
silently failing**.

**Land this:** `baseline-alerts/etcd-snapshot-alerts.yaml` covers snapshots and
quota but has NO alert on `etcd_disk_backend_commit_duration_seconds`,
`etcd_disk_wal_fsync_duration_seconds` or `etcd_server_slow_apply_total`. A
566,442 slow-apply count on one member went unnoticed until now.
Cheap mitigation first: etcd is **70% fragmented** (634MB allocated / 190MB in
use) on all three members — defrag one member at a time.
**Blocking question: is talos00 keepable as an etcd member?**

### blackbox-exporter — 46,466/7d — FIXED TODAY (`17cd4d14`)

97.9% was ONE target. `probe_success{instance="ingress-boomtime"}` was EXACTLY
0 every day since 2026-11-14 — **46 days** — and `IngressPathDown` (critical)
fired on 44 of the last 60 days with nobody acting. The alert file's own
comment warns "a permanently-firing alert is what hid the boomtime one"; that
has now happened a second time, to the boomtime alert itself.

Never a broken app: without a CoreDNS rewrite the probe egressed to the public
internet and died at Cloudflare bot protection. Proven from the probe's own pod
on the same URL seconds apart — default wget UA 200, `Blackbox Exporter/0.27.0`
UA 403 — with Cloudflare anycast DNS and Cloudflare Universal SSL rather than
our cert-manager cert. From the LAN both UAs return 200.

**So the canary was testing the wrong thing.** TALOS-65i2 added it to cross
entrypoint -> middlewares -> service; that holds for auth.knowledgedump.space
(which IS rewritten) and was false here. Fixed with the rewrite, deliberately
NOT by allowing 403 or spoofing a UA — both make it green while still testing
Cloudflare. **Alert-acknowledgement is a separate, unfixed problem.**

### argocd-notifications-controller — 18,048/7d — FIXED TODAY (`17cd4d14`)

Two signatures at 9,018 each. `on-sync-succeeded` and `on-sync-failed` both
deref `app.status.operationState.phase` with no nil guard. Verified why exactly
two: three triggers are subscribed, and exactly two touch `.phase`;
`on-health-degraded` is nil-safe and `on-deployed` has the same bug but is NOT
subscribed. **The log spam was the small half — both triggers were silently
dead, so Discord sync notifications never fired for any app with a nil
operationState.**

### The Alloy prose-severity fallback mis-grades ~7,750/7d across 5 buckets

`alloy/helmrelease.yaml:390` uses `\b\w*(error|exception)s?\b` to catch
`ConnectionResetError` — and also matches the word **"Terror"**, the KEY in
`{"error":0}`, and `errors=0`. Line 393 has no trailing boundary so **movie
titles** match: "Fatal Attraction", "Satanic Panic", "Emergency". The `debug`
rule sits BELOW these, so anything without a recognised structured shape has
its severity decided by prose and loses.

| bucket | misgraded /7d | of total | what it really is |
|---|---:|---:|---|
| stash | 4,555 | 99.3% | `{"error":0}` in a browserless heartbeat |
| aws-inventory-exporter | 1,685 | 40.5% | `errors=0` SUCCESS line |
| unifi-port-forward | 1,328 | 33.3% | app-declared `INFO` |
| alertmanager-discord | 1,722 | 99.8% | **delivery SUCCESS graded `fatal`** because `crit` is a prefix of the alert's own `"severity":"critical"` payload |
| kometa | ~511 | 2.8% | "The Terror", "Panic (2021)" |
| seerr | 136 | 4.7% | ANSI `[debug]`/`[info]` |

This is the comment at `:332-339` coming true a second time — that block exists
because upstream matched `err` inside "clusterroles". Narrower, still not
narrow enough. Fix: case-sensitive `\b[A-Z]\w*(Error|Exception)s?\b`, a
zero-guard for `error":0`/`errors=0`, and structured matchers for Go-slog,
`[tubesync/INFO]` and seerr's post-ANSI `[level][`.

### Other confirmed, not yet fixed

- **seerr** 2,688/7d — holds a STALE Plex pod IP `10.244.0.149`; Plex is
  host-networked at `192.168.1.144`. **Plex library sync has been dead >=7d.**
  Fix is in seerr's PVC settings, not this repo — point it at
  `plex.media.svc.cluster.local`.
- **kometa** 12,945/7d — `rating1: user` with `rating1_image: imdb` and NO
  `operations:` block anywhere, so nothing populates the field the overlay
  reads. `mass_user_rating_update: imdb` fixes the logs AND the feature.
- **mimir** 17,675/7d — ONE line: the `watchdog-heartbeat` receiver posts to
  the literal placeholder `https://heartbeat.invalid/configure-me`. 100%
  self-inflicted.
- **loki** 2,021/7d — `delete_request_store: filesystem` with `s3` storage, so
  the chart emits no directory, the path resolves relative to `/`, and the
  rootfs is read-only. One-line fix to `s3`.
- **loki was NEVER removed** and is load-bearing: 76.9 entries/sec from 4
  writers (including falcosidekick writing DIRECTLY), 8 of 37 dashboards, and
  ZERO dashboards on ClickHouse yet. Removal is correctly gated behind P1
  TALOS-atkc. The deletion checklist omits the falcosidekick writer and the
  blackbox target.
- **grafana-operator** 4,993/7d, 0/24h — stopped because it was FIXED, not
  because it died. 4,947 of it is one 7-minute window matching the Grafana pod
  `startTime` to the second; all 56 dashboards now report Synchronized.
- **kernel-capture** — confirmed my own diagnosis: `alloy-hostlogs` was created
  07:28:42 with NO persistent positions volume, so it re-read from byte 0.
  **It will replay on EVERY restart** until positions get a hostPath.
- **exporters** — aws-inventory-exporter and tdarr-exporter both fail to
  override `handle_error`, so a Prometheus scrape disconnect dumps a full
  traceback. tdarr's 1,992 is really 664 events x 3 lines.

## Agent findings — round 2 (controllers + long tail). All five reported

### 🔴 THE HEADLINE: 1.49M Postgres ERROR/FATAL lines are hidden at `info`

```
error census (all services, 7d)                          : 1,230,681
postgres lines with record.error_severity ERROR/FATAL     : 1,487,933   <- stored as info
   of which SeverityText='error'                          : 0
```

**More Postgres ERROR/FATAL is hidden than the entire error census contains.**
CNPG wraps every Postgres line as
`{"level":"info","logger":"postgres","record":{…,"error_severity":"FATAL"}}`.
The Alloy ladder matches the OUTER `"level":"info"` first
(`alloy/helmrelease.yaml:341`) and every later rule is gated on
`severity_text == ""`, so the inner field is never read. The 11 CNPG services
in the census contributed 1,488 lines — 0.12% — and all 1,488 are noise.

This means **every number in this document's census is measuring the wrong
population for Postgres.** The proposed fix (one rule reading
`record.error_severity` for `logger=="postgres"`, excluding benign sqlstates
`57P03|57P01|08006|08003|08P01`) promotes 128,266 over the same 7d and leaves
1,360,160 correctly at info.

### 🔴 fchat-postgres: a 6-day unrecoverable WAL loop, invisible, while Ready 3/3

Hidden at `info` by the above: `58P01 requested WAL segment already been
removed` 127,791 on the primary, `08P01 could not receive data from WAL stream`
113,907 and `57P03 the database system is starting up` **1,245,436** on
fchat-postgres-2. Dead steady ~2.6 lines/sec for 6+ days, stopping 07:01-07:05
today when I deleted and re-cloned the replica PVC. **The Cluster reported
Ready 3/3 the entire time.** The standby fell behind with no WAL archive to
fall back on, so no `restore_command` — it could only stream, and could never
catch up. Exactly the [[probe-returns-200-while-broken]] shape.

### 🔴 THREE CNPG CLUSTERS HAVE NO BACKUP. One has none via ANY mechanism

Verified directly against the live cluster, 23 CNPG clusters total:

| cluster | storageClass | instances | velero-excluded |
|---|---|---:|---|
| `fchat-bouncer/fchat-postgres` | local-path | 3 | **true** |
| `media-experimental/bibliohazard-postgres` | local-path | 2 | — |
| **`vpn/goblin-history`** | local-path | **1** | — |

No `spec.backup`, no `spec.plugins`, and `No resources found` for
ObjectStore/ScheduledBackup in fchat-bouncer.

- **fchat-postgres** sets `velero.io/exclude-from-backup: "true"` while having
  no CNPG backup — the label exists to hand responsibility to barman, and
  barman was never configured. **Zero coverage via any mechanism**, six days
  after an outage it could only escape by hand.
- **goblin-history is the most fragile database in the cluster**: a SINGLE
  replica on local-path. local-path is hostPath with `reclaimPolicy: Delete`,
  has no CSI driver, and Velero structurally cannot back up hostPath
  ([[local-path-cannot-be-velero-backed-up]]). One PVC deletion is total loss.
  It also violates the standing rule in [[cnpg-always-local-nvme]] — the fix
  for "never 1 instance on local-path" is SCALE TO 3.

Also missing: `cnpg-backup-alerts.yaml` has four rules, all about WAL
ARCHIVING. **Nothing alerts on a replica that cannot stream.**

### Corrections to my own briefing

- **Zot's auth change is innocent, and my fix worked.** Verified anonymous
  `GET /v2/` = 200 and `scene-engine-app/tags/list` = 200. Zot's 10,703 is a
  flat 49-64/hr metronome unchanged across the 16:50 restart — a CORRUPT ORPHAN
  REPO `talos00-registry/scene-engine` (missing blobs + `invalid index.json`),
  re-scanned every 6h by the CVE scanner. Nothing in the cluster pulls it;
  live workloads use `scene-engine-app`/`-face-worker`/`-postgres`.
- **My signature counts are inflated by embedded identifiers.**
  kube-controller-manager's "61 sigs" is ONE shape across 26 CronJob names
  (94%); zot's "9" is ONE shape across 5 digests. Real distinct causes across
  all ten primary buckets: about **eleven**, not 140.
- **traefik is DONE** — the logAIrr typo was 99.75% and stopped 07:13:30. The
  37 remaining events are mostly one real thing: the `bot-wrangler` plugin has
  a REQUEST-PATH dependency on `cdn.jsdelivr.net`.

### Landed this round

- **notification-controller** (`exclusionList`) — was 1,600/hr against Discord's
  ~30/min limit with 45% timing out, and ACCELERATING (643 today vs 104-150
  baseline). The cost was never the log lines: `critical-errors` shares that
  provider and webhook, so **genuine failure notifications were being dropped**,
  worst during heavy commit activity.

### Confirmed, not yet fixed — ranked

1. CNPG severity promotion rule (would have caught fchat in hour one)
2. CNPG replica-streaming alert (nothing watches it)
3. **Kyverno lan-only** — N×M fan-out: `existing-*` rules declare `targets:`
   with NO namespace/name selector, so every change to any of ~270
   IngressRoutes re-evaluates both rules against all of them; two sibling rules
   read the same resourceVersion and collide (1,960 / 1,601, near-equal as
   expected). AND there was a real gap: `hubble-ui`/`hubble-ui-http` lacked
   `lan-only` entirely and **self-healed by attrition after ~3,900
   generations** — its protection exists only in cluster state, not git.
   Fix: declare it in `cilium/ingressroute.yaml` (already the pattern in that
   file) + scope the policy targets to exclude kube-system (its siblings
   document that carve-out; this policy never got it).
4. **beelzebub honeypot is BROKEN** — `plugin "LLMHoneypot" execute error: no
   choices`; LiteLLM reports `gpt-5-nano` deprecated with no live deployment.
   The SSH honeypot accepts the session then returns NOTHING to every command,
   so the deception fails precisely when an attacker engages.
5. **external-secrets / boomtime — DO NOT TOUCH BLIND.** The guard uses
   `{{ fail "..." }}` and **ESO's template engine has no `fail` function**, so
   it is a PARSE error: the guard never evaluates and the ExternalSecret can
   NEVER sync, for any key. Check whether 1Password `boomtime/encryption-key`
   holds a valid 44-char key FIRST — this guards every user's encrypted
   credentials and a careless fix could overwrite an unrecoverable key.
6. zot orphan repo delete; cainjector 7 orphan Secrets (the two risky ones
   verified unreferenced); seerr stale Plex IP; prowlarr `chaptarr`->`livrarr`.

### Do nothing (resolved or self-resolved today)

helm-controller (fixed 15:52:33 by `d5554d4a`), traefik logAIrr sig,
kustomize-controller (`b98ad69c`), sabnzbd, cowrie, kernel-capture, tubesync,
KubeVirt, source-controller. **KubeVirt specifically is NOT the known
cert-rotation gotcha** — no `failed calling webhook` shape in 7d, so
`delete pod -l kubevirt.io=virt-api` would be a misapplied fix.

### Method caveat that affects every number above

The 7d window is effectively ~6.7d — ClickHouse retention starts mid-day
2026-12-22. **Any "onset" dated 2026-11-29 is the retention edge, not a true
start.** And several 7d figures straddle fixes that landed today, so the
24h/6h columns are the only honest read on whether something is still live.

## Session state — second write (before compaction #3)

Everything below is committed and pushed. Nothing depends on conversation memory.

### Landed since the first state write (fa28b425)

| commit | what | verified |
|---|---|---|
| `17cd4d14` | argocd nil-guard (2 silently-dead triggers) + boomtime CoreDNS rewrite | 18,048 + 45,484 /7d addressed |
| `6a836da0` | round-1 agent findings folded in | — |
| `7e43ec72` | flux-notifications exclusionList + round-2 findings | was 1,600/hr, 45% timing out |
| `25f406db` | beelzebub withdrawn, all SSH to cowrie | beelzebub 0/0, cowrie 1/1, weight 100 |
| `220f9801` | 4 Alloy severity rules (CNPG promotion, discord, zero-guard, compound) | all 4 confirmed flipping on live data |
| `df8f225f` | dashboard: workload IO attribution row, 8 panels | all 8 serving via Grafana API |
| `c0d7ece0` | loki delete_request_store to s3; alloy-hostlogs positions hostPath | — |
| `3d100d52` | alloy-hostlogs tail_from_end | probe: broken 4 / control 0 / candidate 0 |
| `f2ffb782` | hubble lan-only declared in git | kyverno conflicts 55/hr to 0 in 90s |
| `20de8015` | mimir gateway nginx config to the key the chart reads | resolver + healthy snippet live |
| `e4d7f1da` | heartbeat blackholed while unarmed, self-arming | both branches rendered and parsed |
| `53f7badd` | corrected a FABRICATED ticket id (TALOS-hbwd to TALOS-qnmc) | — |
| `a626165a` | nosharecache on fatboy-nfs-appdata | probe proved per-mount counters |
| `f55a1597` | GitOps backfill CronJob + scoped RBAC | envsubst doubling proven on a live object |
| `1f065532` | orphan list + batched rollout doc | — |
| sister `d72e991` `3792f65` | scene-engine CI repointed to -app; false claim corrected | live app 1/1, 0 restarts throughout |
| cluster op | corrupt bare scene-engine zot repo deleted | 404, siblings byte-identical, image pulls 200 |

Ticket filed: **TALOS-qnmc** (P2) — arm the external dead-man's-switch.

### Corrections to my OWN work (the half most worth keeping)

1. **mountstats measures the SUPERBLOCK, not the mount.** 78 series carried 9
   distinct values, 35 mounts sharing one counter — the same defect as
   kubelet_volume_stats, which I had just documented and then failed to check
   for. Fixed by nosharecache, proven with a probe PV reporting exactly the
   100 MiB its pod wrote.
2. **An enumeration failure is not data loss.** I called the zot repo
   "unrecoverable" from a 500/404. On disk: index.json 0 bytes but 41 blobs,
   495.9 MB, 5 readable manifests including the exact digest talos-private
   pinned. Deleted by owner decision afterwards, not on the false premise.
3. **`flux reconcile helmrelease` does NOT apply a new spec from git.** It
   re-runs Helm against the EXISTING object. Exited 0 while changing nothing.
   Reconcile the KUSTOMIZATION.
4. **GNU envsubst is not Flux's envsubst** — no `$$` handling, so my local test
   called a correct script a syntax error. Proven on a live object: 24 doubled
   in git, 0 doubled / 39 single live.
5. **My alloy probe grep matched nothing this version emits** and reported 0
   errors for a deliberately broken config. Real marker: "failed to evaluate
   config". Prove the probe can fail first.
6. **I invented a ticket ID** in an operator-facing log line before filing it.
7. **Wrong number in a load-bearing comment** — 83 vs the real 53 Bound PVs.
8. **My apiserver hypothesis was refuted** — the 32% drop was an 02:00 spike
   artifact; post-repair 374/hr against a 374/hr baseline.

### Outstanding

- **cainjector: 4 real orphan Secrets** (not 7 — three already gone), 168/24h:
  crowdsec/crowdsec-root-secret, monitoring/webhook-server-cert,
  home-automation/talos00-wildcard-tls, traefik/kelsboi-wildcard-tls.
  **KEEP traefik/talos00-wildcard-tls** — referenced by TLSStore traefik/default.
  The home-automation copy of that NAME is the unreferenced one. Re-verify.
- **NFS nosharecache batched rollout** — SC + backfill in git; converting needs
  pod restarts in batches of ~10. Do NOT casually convert metube-downloads /
  tubesync-downloads (genuinely double-mounted). See
  docs/nfs-nosharecache-rollout.md.
- **43 Released NFS PVs** (28 postgres fossils), all Retain — deleting the
  objects is safe and reclaims NO NAS space.
- **TALOS-qnmc** — needs an external ping URL in 1Password item
  alertmanager-heartbeat property url. ExternalSecret pre-written in scratchpad,
  deliberately uncommitted (a dangling ES sits permanently NotReady).
- **PARKED BY OWNER: all talos00/etcd work** until the node promotion. No
  intermediary fixes, no defrag, no etcd alerts.

### Standing instruction from the owner

Fix downstream errors, not the logger, unless the logger is the actual issue.

Applied: the 4 Alloy rules were genuine parser defects. Everything else was a
cause fix. Closest calls to silencing are the cowrie/sabnzbd/goblin downgrades —
sabnzbd is defensible (CPython writes it below any logging config); cowrie and
goblin are judgement calls that could reasonably be overturned.

## Session state — third write (before compaction #4)

Everything below is committed AND deployed. Flux lastAppliedRevision == local HEAD, so
nothing is waiting in git.

### The campaign changed shape mid-session

logAIrr error reduction led into the severity ladder, which led into the OTel/Loki
migration. Plan canvas (both halves, with before/after diagrams):
https://claude.ai/code/artifact/b53924c5-56c0-4ac9-9cc3-08cef86a8a6e

### Landed since the second state write

| commit | what |
|---|---|
| `81f720f8` | control-plane VIP 192.168.1.55 on all 3 CPs, no reboot |
| `9320564a` | cluster endpoint -> the VIP (prerequisite for removing talos00) |
| `9346571b` | tests/severity — audits the 41-rule OTTL ladder |
| `622dce9a` | authoritative namespace attribute + first Loki dashboard migrated |
| `521da9c8` | pod-cleanup + talos-cluster-debug off Loki |
| `fa5c445b` | 4 more dashboards (parallel agents) + 9 stale Mimir selectors |
| `16795b36` | dashboard audit can now query ClickHouse |
| `081526c1` | crowdsec-ops + 33 time filters moved to the INDEXED column |
| `60e309a4` | **zero dashboards reference Loki** — TALOS-suxd.6 CLOSED |

Sister repo: `d72e991` + `3792f65` (scene-engine CI repointed to `-app`).

### Epic state: TALOS-suxd — 7 of 12 children closed

Closed: .1 .2 .3 .4 .5 .6 .10. Open: **.7 Delete Loki (UNBLOCKED — next)**, .8 HyperDX
k8s metrics, .9 cleanup sweep, .11 filelog (blocks on .7), .12 severity (blocks on .11).

### THE GOAL (operator's words, quoted from the epic)

"See good-looking LOGS in the HyperDX UI, with SESSIONS, and with TRACES, linked to
METRICS in Grafana and/or HyperDX." Five conditions:

1. Logs well-attributed, no 'unknown' — **ALREADY TRUE, verified this session.**
   TALOS-7e6j says ServiceName is empty on 100% of rows; that is STALE. Measured:
   139,482/139,482 populated, 0 unknown, 162 distinct real names. Close or re-scope it.
2. Traces + log<->trace correlation both ways — **3 of 180 services emit spans**, and two
   of those three are observability tooling tracing itself. Only `boomtime` is real.
3. Sessions from a span — only path is trace<->session; no log->session in HyperDX 2.8.0.
4. Metrics correlation — zero exemplars configured anywhere.
5. Loki + Tempo deleted, nothing silently lost — Tempo DONE, Loki pending.

Conditions 2-4 are barely started. Loki deletion is condition 5 of 5, not the finish line.

### THREE TRAPS for TALOS-suxd.7 (never name-match on 'loki')

1. KEEP `otelcol.receiver.loki "clickstack"` — that IS the ClickStack pipeline.
2. KEEP `discovery.relabel "pod_logs"` — delete it and every pod in HyperDX reads 'unknown'.
3. KEEP `loki.process "faro"`, delete ONLY its `loki.write` forward. Rewiring straight to
   the bridge is type-valid, starts cleanly, and silently breaks per-app RUM.

And: Alloy rejects the ENTIRE config on one error, taking metrics, logs AND traces down
together. Validate the CURRENT config as a control first, then the candidate RE-EXTRACTED
from the YAML — what must be valid is what the file produces.

### Durable findings from this session

- **`LogAttributes['namespace']` is body-contaminated.** HyperDX merges JSON body fields into
  LogAttributes; 100% of mismatched rows had a "namespace" body key. Use
  `ResourceAttributes['k8s.namespace.name']`. ~100% wrong for operators: helm-controller's
  errors scatter across every namespace it reconciles. Same for 'kind' and 'app'.
  Saved as memory `log-namespace-attr-is-body-contaminated`.
- **Filter on `TimestampTime`, not `Timestamp`.** otel_logs is partitioned on
  `toDate(TimestampTime)` with primary key `(ServiceName, TimestampTime)`. Correctness is
  identical (5,801 rows either way); only the index differs. 33 predicates fixed.
- **otelcol failure counters DO NOT EXIST as series** until first increment, so a panel on
  `otelcol_exporter_send_failed_log_records_total` reads "No data" forever and cannot be told
  from "no failures". Deleted the panel rather than ship a blind one.
- **Three dashboards were already broken**, found only by converting them: tor-onion selected
  workloads renamed in the ahmia cutover (all 11 panels blank, plus 15 stale Mimir selectors);
  talos00-memory-deepdive's OOM annotation has NEVER fired on talos00; external-dns "What
  Changed, When" only ever showed the orphan-report dry run.
- **catalyst-rum-ops retired** — 6 genuine RUM rows in 30 days. Its apparent "311 data points"
  were Loki logging the dashboard's own LogQL back at itself.

### Outstanding, unchanged from before

cainjector's 4 orphan Secrets; NFS nosharecache batched rollout; 43 Released NFS PVs;
TALOS-qnmc (heartbeat needs an external ping URL); **talos00/etcd PARKED by owner**.
talos02-gpu's NodeApplyController burst (151,916 errors, last seen 2026-12-29 19:31, source
never located) still wants a ticket.

### Style question still open

Security dashboards use `queryType: "sql"` + `$__timeInterval()`; this session's conversions
use `"logs"`/`"table"` + `$__timeFilter()`. Both execute. Pick one.

## TALOS-atkc resolved — the P1 blocker on Loki deletion does not reproduce (2026-12-30)

`.7` was NEVER unblocked by closing .1/.2/.3/.6 -- it carried a separate P1
dependency, TALOS-atkc, which I missed by reading the epic's children and not the
ticket's own DEPENDS ON. Checked it before deleting anything; it is now closed.

### What the ticket claimed (2026-10-15)

The abuseipdb-reporter CronJob ran for 21s; Loki held 39 lines including
`done: reported 38 IP(s)`; ClickHouse held ZERO, searched three ways. Conclusion
drawn: the dual-write systematically misses short-lived pods, so deleting Loki
would silently destroy the audit trail for EVERY CronJob in the cluster
(backups, etcd snapshots, the MinIO provisioner, the alertmanager pusher, the
hyperdx reconciler, the wedge-busters) -- invisible, because aggregate row
counts look like parity.

### What is true now, measured

The ticket's OWN subject, 7 consecutive days:

```text
day         pods  lines  done_lines
2026-12-30     1    116           1
2026-12-29     1     95           1
2026-12-28     1    106           1
... 7/7 days, `done: reported` present EVERY day
```

And exact parity against Loki on one run: pod abuseipdb-reporter-29976737-jqstg,
ClickHouse 116 rows, Loki 116 rows, ratio 1.00.

A five-point lifetime sweep (Jobs at 5s/15s/30s/60s/120s) landed every line of
every probe, so POD LIFETIME IS NOT THE VARIABLE -- the 5s probe was captured
in full. There is no namespace filter in the collection path, so the probes in
`default` were in identical scope to the ticket's pod in `crowdsec`.

Cause of the original loss NOT identified. Resolved empirically 2.5 months after
filing; the pipeline changed substantially in between (loki.process "pod_logs"
with its four multiline stages did not exist when the ticket was written). I am
recording this as "does not reproduce", not "fixed by X".

### A measurement error of mine worth keeping

My first sweep reported "the final line of every pod is missing, 0 of 5" and I
had a mechanism ready for it: the multiline buffer holding the last block until
max_wait_time=3s and being discarded when the tail ends at pod exit. It was
wrong, and the error was mine -- the probe's third line was
`echo done: lifetime ${secs}s`, which never contained the marker, while my
WHERE clause filtered on `position(Body, marker)>0`. The line was present the
whole time; the query could not see it.

Caught by running a discriminating experiment (last line + immediate exit vs
last line + 10s of silence) that predicted a difference and found none. The
negative control is what makes the corrected result trustworthy: arms A/B report
done_rows=0 because those pods genuinely never printed that string, proving the
predicate discriminates rather than matching everything.

LESSON, the generalisable half: when a filter and a predicate are both applied
to the same field, an absence can belong to either. Query by a key that is
structurally guaranteed to be present (here `LogAttributes['pod']`) before
concluding data is missing.

### Two ticket claims that are now stale

- "the ClickStack collector's `otelcol_*` metrics are NOT scraped into Mimir at
  all" -- STILL TRUE. The `otelcol_exporter_*` series in Mimir are job=alloy and
  job=integrations/self, i.e. ALLOY's own otelcol components, not ClickStack's
  collector. (The monitoring-ops panel landed yesterday measures Alloy->ClickStack,
  which is the Alloy exporter, so that panel is correct -- but the alert gap the
  ticket names is real and still open.)
- "that alert is firing RIGHT NOW at 2.51/s" -- STALE. Measured
  sum(rate(loki_write_dropped_entries_total[5m])) = 0. Loki is not rejecting
  writes today.

### The asymmetry to understand before editing Alloy

The two legs of the dual-write are DELIBERATELY not symmetric:

```river
loki.source.kubernetes "pods" forward_to = [
  loki.write.default.receiver,        // RAW, unprocessed, on purpose
  loki.process.pod_logs.receiver,     // ClickStack leg: 4x multiline + drop + regex
]
```

So there is a SIXTH loki-named component beyond the epic's three traps:
`loki.process "pod_logs"` is the ClickStack leg's processing and MUST SURVIVE --
deleting it on a name match strips every multiline join and the kometa
decoration drop. The epic's trap list names `discovery.relabel "pod_logs"`; this
is a different object with the same suffix.

Full keep-list, by name, all six:
```text
KEEP   otelcol.receiver.loki   "clickstack"  -- IS the ClickStack pipeline
KEEP   discovery.relabel       "pod_logs"    -- produces app/container labels
KEEP   loki.process            "pod_logs"    -- the ClickStack leg's processing
KEEP   loki.process            "faro"        -- strip only its loki.write forward
KEEP   loki.source.kubernetes  "pods"        -- strip only its loki.write forward
DELETE loki.write "default" + otelcol.exporter.loki "default"
```

## Fourth state write — the night of 2026-12-30/31

### Loki: BOTH remaining writers cut, and a false report corrected

`815717c4` cut the pod-log leg. I then reported writes had stopped, citing the ingest
counter as ABSENT. **That was wrong.** There is NO Loki ServiceMonitor (0 cluster-wide,
because `serviceMonitor.enabled` is a DEAD chart key in chart 6.x, which reads
`monitoring.serviceMonitor.enabled`), so the counter was never in Mimir at all. Read from
the pod with a real delay it was plainly still climbing:

```text
t=0s  6918369 → t=45s 6918381 (+12) → t=90s 6918394 (+13)
```

`32771bfd` cut the two survivors neither the ticket nor I had listed: `alloy-hostlogs`
(kernel-capture + netconsole) and `falco`/falcosidekick. The kernel-capture gate was
checked FIRST — ClickHouse held 2,295,360 rows with the newest seconds before the cut.

RULE: for Loki, read `loki_distributor_lines_received_total` from the POD. Absent in
Mimir means UNMEASURED, not zero.

### The teardown blocker was in a sister repo

The ahmia ops console read Loki in shipped, deployed code — `goblin-site`, 9d uptime, with
a NetworkPolicy explicitly permitting TCP/3100. Ported to ClickHouse and deployed
(ahmia `a36298b` + `070774e`), verified live from the running pod:

```text
panel crawl_rate ok 180 · pages_total ok 5109 · items_total ok 4228 · memory ok 505
```

TWO HALVES REQUIRED: the Python change alone yields panels reading "unavailable" with no
indication why, because a default-deny egress drop is silent at the application.

THE IMAGE IS DIGEST-PINNED. Had I stopped at "pushed", only the NetworkPolicy would have
deployed while the code sat inert behind `goblin-ea1fc9f@sha256:…` — with ArgoCD reporting
Synced and Healthy throughout. That repo's own CI header documents this exact failure
happening before. Verify: Zot tag → live pod image → the data path itself.

### Correlation: 2 of 3 steps

`48a80bef` Mimir `max_global_exemplars_per_user: 0 → 100000`. It was OFF — Mimir's own
default — confirmed with `?mode=diff`, which prints only non-defaults and returned nothing.
That is why the exemplar rate measured 0.

`1a957292` spanmetrics + the `otelcol.exporter.prometheus` bridge. Tracking as projected:

```text
tuples 1 → 58 · bucket series 18 → 1044 · exemplar rate 0.02 → 2.32/s · overflow ABSENT
```

Exemplars carry real trace IDs, verified through `/api/v1/query_exemplars`.

STEP 3 NOT DONE: `exemplarTraceIdDestinations` needs the EXTERNAL-url form. Grafana
hard-codes `queryType: "traceql"` for the internal link and
`grafana-clickhouse-datasource` does not implement it — the concrete cost of having
deleted Tempo.

### Auto-instrumentation: 1 → 4 workloads, and the SDK cost is now measured

`aws-inventory-exporter`, `tdarr-exporter`, `alertmanager-discord`,
`external-dns-cf-exporter`. Five services now emit spans, up from three (two of which
were observability tooling watching itself).

SDK MEMORY OVERHEAD, measured two ways from Mimir history rather than guessed:

```text
tdarr-exporter          16.6Mi → 49.4Mi   +32.8Mi
aws-inventory-exporter  96.0Mi → 121.9Mi  +25.9Mi
```

~26–33Mi. Both 64Mi exporters were raised to 192Mi IN THE SAME COMMIT as the annotation —
annotating first and raising later is a window where an OOMKill is the expected outcome.
That number also rules OUT `crowdsec-decision-exporter` (101Mi of a 128Mi limit, so it sits
on the boundary — and it is egress-blocked besides).

FIVE GATES, all now documented on the Instrumentation CR. Gates 1–2 were hit; 3–5 found by
auditing all 175 pod templates first:

1. the workload's own command overwrites the injection variable (append, don't replace)
1b. `python -I` is ISOLATED MODE — it ignores every `PYTHON*` var, so appending cannot help
2. the operator's default SDK image is broken on Python 3.13+ (pin 0.67b1)
3. the pod webhook EXCLUDES kube-system / flux-system / kube-node-lease / kube-public
4. default-deny egress silently drops spans in six namespaces
5. the webhook is `failurePolicy: Ignore` — an operator outage skips injection silently

NOT a gate, contrary to expectation: `readOnlyRootFilesystem` is fine.

### Falco: noise cut, paging deliberately still off

`8f967725`. Measured 7d: this ONE rule produced 726 of 783 criticals (93%) while Honeypot
Container Breach produced 57 — and all 726 were apps re-executing their own binaries
(pihole-FTL 400, gitea 179, ffprobe 48, blender 5). Four excluded on ns+container+exepath
identity. TWO LEFT FIRING ON PURPOSE: `node` under `/opt/hostedtoolcache` (version-pinned,
empty k8s metadata) and `controller-gen` from `/tmp/go-buildNNN/` — excluding either needs
a prefix exception over a world-writable directory, which is a security trade, not a noise
fix. 53 events/7d is a tolerable residue.

`FalcosidekickOutputFailing` is now VACUOUS: with zero outputs there can be no output
errors, so it cannot fire and its series is absent. A rule that cannot fire reads as
healthy. Tracked on TALOS-i3u1 along with the 3-step plan to make paging viable.

### My own measurement errors this session, all caught by checking

1. "Writes stopped" — read metric-absent-from-Mimir as Loki-not-receiving.
2. "Discord remains the only output" — `DISCORD_WEBHOOKURL` is empty; it never worked.
3. "0 of 39 dashboards" — it is 41; two XRD dashboards were invisible to the audit
   (fixed `53c82b4d`, suite 864 → 876).
4. "init=NO" on the new pods — my check tested for the substring `otel`, which does NOT
   appear in `opentelemetry`. They were instrumented all along.
5. The ahmia port's first pass replaced 2 of 6 monkeypatch targets; the tests caught it,
   and stashing the edits to re-run at HEAD is what distinguished my regression from the
   missing local deps that looked identical.

## Fifth state write — the Fable-5 whole-system audit and its remediation (2026-12-31)

A Fable-5 subagent audited the whole cluster read-only and returned 10 findings plus
contextual notes. Eight are fixed and verified below; the audit itself got one thing
wrong, which is recorded because the error is instructive.

### The one with a deadline

`goblin-index-lifecycle` had **never completed a single run** since 2026-12-17, and the
month boundary was ~19h away. Three separate bugs, each hiding the next:

```text
583572a  BusyBox has NEITHER GNU `date -d` NOR BSD `date -v`. Both fallback arms
         failed -> step 1 died -> retention and alias rebuild never ran at all.
         Actual log: "date: unrecognized option: v" + BusyBox usage text.
d19a790  `curl -s` exits 0 on 404, so the existence guard never skipped anything.
         The alias POST therefore carried adds for two non-existent indices,
         returned index_not_found_exception, and `curl -f` exit 22 killed the script.
0e4e7f3  THE WORST ONE: the first SUCCESSFUL run deleted the index step 1 had just
         created, because the delete guard used KEEP (retained-data window), which
         excludes next month. Exit 0. The job undid its own purpose and reported
         success, so the January hazard was never mitigated even on a completing run.
```

End state verified: `onions-2027-01` exists with `domain: {'type': 'keyword'}`,
`dynamic: false`, 11 fields, created from `mappings_tor.json` rather than dynamically.
`lastSuccessfulTime: 2026-12-31T04:51:20Z` — the first ever.

TRACE, DO NOT THEORISE. I proposed two causes before tracing and both were wrong. One I
even *tested* against live ES and it passed — because I simplified the request body to a
single add for an index that exists, dropping the exact detail that causes the bug. A
reproduction missing the triggering detail exonerates the code every time. `sh -xec`
named the failing command in one run.

### Pi-hole replication: dead 17 days, and reporting success

Two defects, the second of which made the first unobservable.

```text
live lease:   cilium-l2announce-pihole.pihole    (DOT — Cilium renamed it)
script read:  cilium-l2announce-pihole-pihole    (HYPHEN)
```

Every cycle logged "no L2 lease holder yet; skip" and returned early, for 17 days and
1,382 restarts, while the pod reported 2/2 Running.

And `LAST_SUCCESS_TS=$(date +%s)` at line 237 seeded the success metric AT BOOT. The
worker is liveness-killed every ~12–18 min, so every boot re-seeded it and
`time() - nebula_sync_last_success_timestamp_seconds` perpetually read ~12 minutes.
Measured mid-outage: **751s**. "Last synced 12 minutes ago", after 17 days of zero
successes.

Fixed in `53d5289c`. Verified by EFFECT, not status:

```text
10.244.2.130 config drift -> imported (FTL restart)   x4 replicas
primary=pihole-1 imported=4 skipped=0 failed=0        <- first real sync
primary=pihole-1 imported=0 skipped=4 failed=0        <- converged
pod: 2/2, 0 restarts, stable
```

RULE: never seed the field that distinguishes "working" from "running". A heartbeat may
be seeded; a success may not.

MY FIRST FIX FOR THIS DID NOT WORK and would have shipped as one: I used a prefix match
over `kubectl get lease -o name`, which needs `list`. The SA has `get` only, so it
returned empty — silently, the same defect class I was fixing. Caught by testing in-pod
before committing. The shipped fix tries both known names with `get`.

### wedge-buster: never succeeded in 5.5 months, and double-bounced

```text
wedge-buster-alloy             created 2026-07-15   lastSuccessfulTime: None
wedge-buster-mimir-query-path  created 2026-07-15   lastSuccessfulTime: None
wedge-buster-cdi-certs         created 2026-08-12   last success 2026-11-25
```

`rollout restart` needs get+patch and worked throughout. `rollout status` uses an
informer and needs **list+watch on the resource** — not on its `/status` subresource,
which is what the RBAC granted. Verified: `get yes · patch yes · list NO · watch NO`.
So it timed out for the full 5 minutes, `set -eu` failed the Job, and `backoffLimit: 1`
issued a SECOND rollout restart mid-rollout — Alloy twice every Sunday, Mimir's query
path twice every Monday, for 24 weeks.

`cdi-certs` failed differently: `kubectl wait pod -l ...` resolves the selector to pod
NAMES at invocation, so it caught the pods it had just deleted and died on NotFound.
Now uses `rollout status` on the Deployments, which only works *because* of the RBAC fix.

Fixed in `2efc047d`. Verified: `can-i list/watch deployments -> yes`, and the live
CronJob carries `rollout status`.

I first wrote that wait as `--for=condition=Available`, which gitleaks flagged
(generic-api-key, entropy 3.58 on "Available"). I started writing an allowlist regex and
stopped — suppressing a scanner to keep a worse implementation is the wrong trade when
the better implementation needs no suppression.

### Two alerts that could never fire

```text
CiliumPolicyImportFailures  cilium_policy_import_errors_total   0 series/30d (removed upstream)
                        ->  cilium_policy_change_total{outcome="fail"}   1080 series live
KubeVirtVMDown              kubevirt_vmi_phase_count            0 series/30d
                        ->  kubevirt_vm_info{status_group="error"} == 1
```

The Cilium one is the serious half: a failed CiliumNetworkPolicy import was invisible, in
a cluster whose entire east-west security model is CNPs.

**THE AUDIT'S PROPOSED REPLACEMENT WAS ALSO WRONG.** It suggested `kubevirt_vmi_info`;
that is absent too. The emitted family is `kubevirt_vm_*` with no `i`. A one-character
substitution would have shipped as a fix and stayed exactly as dead.

And "not Running" was the wrong question anyway: `kubevirt_vm_info` carries status but NO
desired-state label, and the cluster's only VM (gaming/windows-gameserver) is
deliberately Halted. A naive fix would have fired permanently — joining the standing-red
set that the audit's own finding 9 blames for hiding real alerts. Fixing an alert into
permanent noise is not fixing it.

Fixed in `6cdc5d8c`, both armed-and-can-fire proven against live Mimir.

### Two resource/policy fixes

`feb0f7df` — the ClickStack OTel collector, the **sole ingest point for the only log
store**, was OOMKilled 226 times in 23 days (`exitCode 137`) at a 768Mi limit. Each kill
drops whatever is in flight, silently, and since Loki's writers were cut today there is
no second copy. Raised to 2Gi; verified live at 2Gi with 0 restarts. A `memory_limiter`
processor would be better but the pipeline is OpAMP-managed, not declared here.

ahmia `9b907dd` — `goblin-history` was the **only unmonitored database** in the cluster
for 12 days: its NetworkPolicy permitted 5432 and 8000 but not the CNPG metrics port, so
`up{pod="goblin-history-1"}` was 0 and every `cnpg_*` alert was blind to it. It is also
the documented single-instance / local-path / **no-backup** cluster, so monitoring was
the only warning available. Verified after: **`up = 1`**.

### Still open from this audit

- **ArgoCD↔Kyverno sync war**: `catalyst-llm` and `dungeon-library` have synced ~4,000
  times each in 7 days over the Kyverno-injected `lan-only` middleware. No exposure
  window, but both sit permanently OutOfSync, which masks real drift. Fix is the one
  already proven on hubble: declare `lan-only` in the app repos, or add
  `ignoreDifferences` for `spec.routes[].middlewares`.
- **ClickHouse readable unauthenticated from any pod** — 179M log rows, no credentials,
  verified cross-namespace. Needs a password on the `default` user or a CNP. Real blast
  radius (HyperDX, the collector and logAIrr all connect), so not a drive-by change.
- **Two Dagster alerts** in the catalyst-data sister repo: one matches a summary quantile
  against histogram instrumentation, the other divides by an unlimited container's memory
  limit and fires at `+Inf` forever on 12 CNPG containers.
- **Two ProtonVPN counters** are lazily registered, so the first N failures are
  structurally uncounted. Needs pre-registration at 0 in the operator — another repo.
- **gpu-relay** has been CRITICAL-red for 17 days by design (socat probing a deliberately
  absent GPU box). Should scale to 0 when no XGPUInstance exists.

### A credential I exposed, and removed

`sh -x` echoes `-u elastic:$ES_PASSWORD` on every curl, and those traces land in the
cluster log store — which is readable unauthenticated from any pod, with a **30-day**
TTL. My trace put the ES password there: 10 rows, with **zero** present beforehand, so
it was unambiguously mine. Removed with `ALTER TABLE default.otel_logs DELETE WHERE ...`,
mutation confirmed `is_done=1 parts_to_do=0`, 0 rows remaining, and re-verified
unreadable from an unrelated namespace. Rotation of `goblin-es-credentials` is still
worth considering since it was briefly cluster-readable.

If this script needs tracing again: `set -x` around only the non-curl sections, or pass
credentials via `--netrc` rather than `-u`.
