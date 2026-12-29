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
