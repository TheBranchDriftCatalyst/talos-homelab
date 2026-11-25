# Session Status — talos-homelab

<!-- closeout:header -->

**Kind:** Talos Kubernetes homelab · infra + GitOps · **Tracker:** beads (`bd`) · **Updated:** 2026-11-14
**Pick up here:** `TALOS-fxo2.4` (P0 — MinIO's image no longer exists upstream; it survives only in one node's containerd cache, and Velero, the CNPG WAL archive and Mimir storage all sit behind it) · **Deadline item:** none; the relocation completed 2026-11-14 and `TALOS-tvaw` remains the standing security debt, open since 2026-10-16

<!-- /closeout:header -->

> Maintained by `/closeout-session`. Newest session first. The index keeps the **last 10**;
> older entries move to [`docs/session-archive.md`](docs/session-archive.md).
> See [How this file is maintained](#how-this-file-is-maintained) before editing by hand.

---

## 30-second orientation

Multi-node Talos cluster, dual GitOps (Flux for infra, ArgoCD for apps). Everything under
`infrastructure/` and `applications/` deploys by committing to git; there is no deploy script.

**The live effort is the SOTA GPU node; two older efforts remain open.**

1. **Ephemeral GPU inference plane** (`TALOS-5drv`, formerly `TALOS-iymy`) — _the live one_. An
   `XGPUInstance` Crossplane claim provisions a bare AWS GPU box on demand; weights stream from S3
   into vLLM; a relay Pod in-cluster holds the SSM tunnel so nothing on a laptop is in the path.
   Design and reasoning live in [`infrastructure/base/aws/architecture.md`](infrastructure/base/aws/architecture.md)
   and [`ROADMAP.md`](infrastructure/base/aws/ROADMAP.md) — **read those, not this paragraph**. Note the
   earlier Headscale-mesh plan was dropped: the box joins nothing. Nothing is running; off is the
   deliberate default. See Now/next.
2. **Docs as projection** (`TALOS-f0sd`) — open; was the live effort on 2026-09-19. The tree is pruned
   from 105 to 37 files and `docsgen` (a portable Go linter at `dev/docs-generator/`) reports drift; the
   generator half remains.
3. **Security campaign** (`TALOS-a13n`) — paused deliberately after a principal review. `a8vo.4` (P0) is
   the one live thread — partly remediated this session, entrypoint-default finish outstanding.

If you are here to do something else entirely, that is fine and probably correct. Read
[Standing gotchas](#standing-gotchas) first — most of them cost real outages to learn.

<!-- closeout:next -->

## Now / next

### Now — `TALOS-fxo2.4`, MinIO's image does not exist upstream

|  |  |
| --- | --- |
| What | `quay.io/minio/minio:RELEASE.2024-11-07T00-52-20Z` returns 401 and the repo reports **zero active tags**; an in-cluster pull of the same tag from Docker Hub also fails to resolve. Verified with a real pod, not a registry API probe — an earlier API probe 401'd on `:latest` too and proved nothing. |
| Why it is first | The only reachable copy is in **one node's containerd cache**. Velero, the CNPG barman WAL archive and Mimir's blocks storage all sit behind MinIO, so a cache prune or a node rebuild takes out every backup path at once. |
| Stopgap in place | `nodeSelector` pins it to that node, plus `platform-data` priority so it can preempt onto it. Both are recorded in `infrastructure/base/minio/tenant.yaml`. This is a stay of execution. |
| Real fix | Mirror the cached image into the in-cluster Zot registry and repoint the Tenant. `talosctl` has no image export, so it needs a privileged pod with containerd socket access. Then audit every image in the repo for upstream availability — anything alive only in a node cache is the same landmine, and a cold boot is what detonates it. |

### Next — `TALOS-fxo2.6`, boomtime-postgres deadlocked

|  |  |
| --- | --- |
| State | Zero running instances. The designated primary's PVC is `dangling` (volume Bound, `pvcStatus: ready`, no pod) while a join pod waits to stream from a primary that never starts. Deadlocked since the 2026-11-07 rehearsal and unnoticed for a week. |
| Do not chase | The Cluster's `phaseReason` blames the barman-cloud plugin. The plugin is up, its service is reachable from both operator nodes, and 22 of 23 clusters are healthy through it. That text is **stale status**, not a live cause — it misled this session twice. |
| Approach | Trace CNPG's reconcile path to find what fails _before_ status is written. The data is intact on a `ready` PVC and nothing else depends on boomtime, so there is no pressure to guess. |

### Active — `TALOS-tvaw`, rotate every exposed credential

|                 |                                                                                                                                                                                                                 |
| --------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| What it is      | Six open tickets whose job is to REPLACE a credential already known to be exposed, collected 2026-10-16 because they were scattered and kept outliving the sessions that filed them.                             |
| Order by REACHABILITY, not the priority field | A secret in public git is readable by anyone forever; one in a local transcript needs this machine first. `TALOS-tmqq` goes first — `minio123` across 12 files in a PUBLIC repo, and MinIO backs CNPG backups, Loki, Mimir and the ClickHouse store. It outranks the two P1 transcript leaks despite sharing their priority. |
| Then            | `TALOS-1e9` (GitHub PAT, global `curl -v`) and `TALOS-7e8z` (HyperDX key, pod env dump) — same class, two mechanisms. Then `TALOS-z7b6` (git history, needs provider-side checks), `TALOS-pmbi` (.envrc), `TALOS-lvec` (bouncer keys in Loki). |
| Done means REVOKED | Not "a new credential exists". Rotating without revoking leaves the exposure exactly where it was. Verify the old value is rejected, and never print either value — compare sha256 prefixes or byte lengths.  |
| Why it needed an epic | The failure mode is social, not technical: each was filed correctly, at the right priority, by whoever caused it, and then the session ended. Prevention (`TALOS-031k`, `TALOS-tdec`) is tagged `credential-rotation-adjacent` and deliberately NOT parented here, so this epic can close. |

### Also open — `TALOS-tg53`, CNPG WAL archiving and the alert that does not exist

|                |                                                                                                                                                                                                                             |
| -------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Why this first | zipline's archiving was dead for **31 days** while its base backups reported `completed` daily. Backups you cannot restore are worse than none, because they stop anyone looking. Fixed and verified; the fleet is not.      |
| Suspect        | `whisparr-postgres` — `pg_stat_archiver.failed_count = 18`. `bt-radar-postgres` — `last_archived_wal` **empty**, apparently never archived a WAL, yet 31 completed base backups. Both report `ContinuousArchiving: True`.    |
| Method         | Per-cluster `pg_stat_archiver`, not directory mtimes — mtimes cannot distinguish broken from idle, and three of four "stale" clusters turned out merely idle. See Standing gotchas.                                          |
| The durable fix | Alerts: one on `ContinuousArchiving: False`, one on archive staleness that is **immune to the idle-database false positive**. Their absence is why this went unnoticed for a month.                                         |
| Also in scope  | `fchat-postgres` has no ScheduledBackup (21 for 22 clusters); `s3://cnpg-backups/poc2` is orphaned data from a deleted cluster.                                                                                              |

### Also open — `TALOS-qzbh`, the MEGA-LOG error campaign

|              |                                                                                                                                                                                                                      |
| ------------ | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Where it is  | **24 of 36 closed.** traefik, goldilocks, zipline, Phase 0 and kube-controller-manager done; real errors roughly 9,365 → 6,200/h on the original basis. A fresh census on 2026-10-20 measured **181,992 error lines/24h against a 309,410 baseline (41% down)** — different basis, do not mix the two figures — and **the 24h window still contains pre-fix errors**, so the three largest services in it (falcosidekick 86k, version-checker 29k, kube-controller-manager 29k) are residue from fixes already shipped. First clean read is 2026-10-21. **The tooling has MOVED** to the sibling repo `../logAIrr` (`reference/mega-log-analysis/`), where it is being ported to Go as a weekly operator — see `../logAIrr/SPEC.md`. `task dev:logs:*` no longer exists here. |
| Next cheapest | **`TALOS-qzbh.7` sabnzbd (1 signature) — start here.** The 2026-10-20 census puts it at ~480/h, matching its 2026-10-15 baseline of 479/h, so it is untouched and now the largest real source. Then `.10` mimir (1), `.9` frigate (1). `.6` cowrie is already filed as `TALOS-3qe4`/`TALOS-39am` — adopt, don't re-file; it is a honeypot and logging attacks is its job, so weigh whether it belongs in this campaign at all. |
| The gate     | `TALOS-qzbh.1` (Phase 0) still blocks the severity re-baseline. 46% of rows marked `error` are not errors; until it lands every burn-down number mixes real fixes with mislabelled noise.                             |
| Standing rule | Swarm agents are **propose-only** — no commits, no cluster changes.                                                                                                                                                 |
| **Explicitly NOT next** | The Falco **redirect-STDOUT** rule (7,204/day, 6,729 of it two busybox `metrics` httpd sidecars). Both an exception and a dashboard filter were proposed on 2026-10-20 and **both were declined** — the rule is `notice` and Discord is critical-only, so it pages nobody, and the exception would buy readability at the price of a real blind spot. Do not re-propose unasked. Likewise version-checker's 26 remaining `registry.talos00` failures: that hostname resolves only on the nodes via Talos `extraHostEntries`, and version-checker has no `prefix`/`api_url` split, so it needs `hostAliases` plus ESO credentials — a project, not a cleanup. |

### Also open — `TALOS-fzt7`, align the hot-ones overlays

|                  |                                                                                                                                                                                                                      |
| ---------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| State            | The extraction itself is **done and verified** (`TALOS-xr14`/`TALOS-6j4p` closed): hot-ones runs from its own ArgoCD Application, source `hot-ones` repo `k8s/cluster`, still in `media-private`. **`prune: true` is restored on both apps** — nothing is left disarmed. |
| What is left     | `k8s/` now holds `base` + `local` (Tilt) and `cluster` (ArgoCD) side by side. Fold them into `base` + `overlays/{local,cluster}`.                                                                                     |
| The rule         | A resource moves into `base` **only if the cluster overlay still renders byte-identical to live**. Postgres can never be shared — plain `StatefulSet` vs CNPG `Cluster` are different kinds. The Deployment is the risk: strategic merge reorders env/volume lists, which is a silent prod change. If it will not share cleanly, the cluster overlay keeps a full copy and `base` holds less. |
| Guard            | Set `prune: false` on the `hot-ones` app before changing its `path:` — a path that renders empty or partial under `prune: true` deletes live resources.                                                                |

### Also open — `TALOS-x1sb`, Level 2: arm the relay Pod and run the first real end-to-end test

|                      |                                                                                                                                                                                                                                      |
| -------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| **Resume here**      | Everything for Level 2 is committed and **disarmed**. Arm `gpu-relay-user.yaml` in `aws/apps/kustomization.yaml` **first** and wait for the secret `gpu-inference/gpu-relay-creds`, then `relay-deployment.yaml` in `gpu-inference/`. Out of order the Pod sits in `CreateContainerConfigError`. |
| Then, in order       | `scripts/check-spot-avail.sh` → arm `inference-node.yaml` → watch `/var/log/gpu-init.log` (and `gpu-init.FAILED`) over SSM → **`curl http://ollama.talos00/v1/models` from the Mac with no tunnel running** → re-comment the claim and sweep both regions for orphans. |
| What this finally proves | Nothing has served a token yet. Unexercised: whether `CreateFleet` accepts a launch template with no subnet and no AZ; the `nvidia-smi` TP derivation; the Run:ai streamer reading `s3://`; and `terminateInstances: true` actually stopping the bill. |
| Cost                 | ~$2.24/hr for the 1× L40S. Expect capacity failures — L40S spot placement scores 1/9 and on-demand refused region-wide in us-west-2.                                                                                                  |

### Also open — `TALOS-hnod`, account-wide AWS inventory with orphan detection

|            |                                                                                                                                                                                                      |
| ---------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| State      | **Uncommitted, unreviewed agent work in the tree** — `exporter.py`, `deployment.yaml`, `kustomization.yaml`, `aws/inventory-ro-user.yaml`, plus new `alerts.yaml` and `rbac.yaml`. All parse; none reviewed. |
| Why it matters | It is the thing that would _tell you_ something is quietly billing. Classification is exact, not heuristic: upjet tags everything with `crossplane-kind`/`crossplane-name`, and `crossplane-name` **is** the MR name — so tagged-with-no-MR means orphaned. |
| Note       | Resource Explorer is the primary API (verified: default views already include tags, and it sees untaggable resources the tagging API misses). Two gaps need an AWS **write**: us-east-2 has no index, and nothing is an AGGREGATOR. |

### Still P0 — `TALOS-a8vo.4`, host-spoof reaches everything (partly remediated)

|             |                                                                                                                                                       |
| ----------- | ------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Unchanged   | The **exemption inventory** + the Traefik entrypoint-default inversion are still the careful finish. `a8vo.4` remains open and still outranks most things. |

### Explicitly not next

- **Do not flip `catalyst-inject-nav` to the per-identity manifest.** It is shared by 47 hosts
  and 18 of them cannot authenticate (no forward-auth, bare `authentik`, or plain HTTP). The
  endpoint answers 400 there and the bar does not render at all. Cutover is per-app, on an
  app's own injector, and only when it has one, is on `authentik-lan`, and is on websecure.
- **Do not retire the public manifest path** (`TALOS-ge56.4`). The operator replaced the
  sidecar as its _producer_, but ~50 apps still read it and most of them structurally cannot
  move. Phase 6 retires the sidecar, not the path — and its audit must run against a live
  capture, not the committed corpus (36/47 hosts vs 53/72 live).

|                                                        |                                                                                                                                                                                 |
| ------------------------------------------------------ | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Scale-to-zero / `TALOS-5drv.5`                         | Deferred **on purpose** until a cold boot is boring, and its old design is known broken (`TALOS-x1sb`). It is also blocked behind the relay Pod — there is nothing for a scaler to target until a Pod exists. |
| Level 3 / KubeSpan (`TALOS-5drv.6`)                    | Discovery only. It needs neither Nebula nor a lighthouse, but KubeSpan is not enabled on any of the 5 nodes and NVIDIA-on-Talos is **not** solved — `talos02-gpu` is an Intel node. De-risk with one cheap non-GPU Talos worker first. |
| Launching `inference-node-235b` (4× L40S)                    | ~$5.17/hr, and 48 vCPU is the entire us-east-2 G/VT quota. Needs the one-time S3 key copy in its header first, or the first boot re-pulls 124.6 GB from HuggingFace. |
| Removing KEDA                                          | Core is load-bearing for `openscad/manyfold-performance-worker`, `boomtime/boomtime-jobs` and `crossplane-demo/demo-celery`. Only the nginx proxy was deleted; leave both HelmReleases alone. |
| Raising G/VT quota past 48                             | One rig at a time is the invariant. Quota should be headroom, never a brake — that mistake is already recorded in `aws/apps/kustomization.yaml`. |
| Pointing the hot-ones ArgoCD app at `k8s/base` or `k8s/overlays/local` | That is the **Tilt/local-dev** set, not a second copy of production: own `hot-ones` namespace, plain `postgres:18` StatefulSet instead of CNPG, a dev-registry image, and no ingressroute/ExternalSecrets/chat/cam/Stash wiring. It would deploy a different app with the wrong database into the wrong namespace. Production manifests are the talos-private ones. |
| Filing or chasing `kyverno-admission-controller` / `crowdsec-lapi` error volume | They are the #1 and #4 error sources by raw count and **100% misclassified** — kyverno logs `TRC`, crowdsec logs logfmt `level=info`, and the ClickStack collector marks both `error`. Six services are entirely noise. They dissolve when `TALOS-qzbh.1` lands; investigating them now sends someone after `"Saved checkpoint for VPA"`. |
| Reinstating goldilocks or VPA | Removed deliberately (`da4b3b82`). Its 1,808 err/h were missing RBAC to list the operator CRDs that own pods here, which was fixable — the operator's call was that the dashboard "barely works right". All 94 VPAs were `updateMode: Off`, so nothing ever acted on a recommendation. |
| Moving hot-ones out of `media-private` (`TALOS-17hl`) | Costed, not forgotten. It needs the `scene-engine-metadata` Secret reflected (Secrets do not cross namespaces) **and** `STASH_URL` changed off the bare `http://stash:9999`. That turns a zero-diff ownership move into a live reconfiguration of the app's content source. |

### Explicitly NOT next — pinning Cilium `devices`

An open ticket proposed pinning Cilium's device list so auto-detection could not drift. **Do
not.** The adversarial audit called it actively harmful: a name-based list reintroduces exactly
the instability it targets (interface names are not stable across reboots — that is the
suspected original trigger), and it would have to enumerate five differing NIC names in one
DaemonSet-wide value. The MAC-based `ignore` patches on talos01/talos03/talos06 remove the
ambiguity at source instead, and proved themselves at the move: two nodes were cabled into the
wrong ports and stayed _dark_ rather than coming up half-broken. Closed as won't-do
(`TALOS-fxo2.1`).

<!-- /closeout:next -->

---

<!-- closeout:sessions -->

### 2026-11-06/14 — The cluster moved house: shutdown hardening, and five silent failures a reboot exposed

**Commits:** 19 · **Scope:** `scripts/`, `configs/patches/`, `infrastructure/base/{priority-classes,kyverno-policies,minio,registry,traefik,catalyst-cnpg-appdb}`, `applications/tubesync`

**Filed:** `TALOS-fxo2` + `.1`–`.6`
**Closed:** `TALOS-ozfe.1`, `TALOS-fxo2.1` (won't-do), `TALOS-fxo2.2`, `TALOS-fxo2.3`, `TALOS-fxo2.5`
**Carried:** `TALOS-fxo2.4` (MinIO's image no longer exists upstream), `TALOS-fxo2.6` (boomtime-postgres deadlocked), `TALOS-fxo2` (parent)

The cluster was physically relocated and came back: 5/5 nodes, etcd reformed to 3/3 with no
bootstrap, Flux 79/79. Both verify checks written after the rehearsal passed on their first
real cold boot. What made that possible was a rehearsal a week earlier that went badly, and
the eight days of hardening between.

**The rehearsal found that a reboot is a different machine.** talos01 came back `Ready` with
etcd 3/3 while its Cilium overlay was dead — `cilium-health` showed `Node: 1/1, Endpoints: 0/1`.
It was the only dual-NIC node, both cabled to one subnet; Talos DHCPs every link and Cilium
bound both, and upstream permits only one device for direct routing. It had worked for months
— the reboot changed which device auto-detection picked. Both CoreDNS replicas sat on that
node's peer, so every pod on talos01 lost DNS, `source-controller` could not resolve github,
and 76 of 78 Kustomizations went red. One fault, four wrong-looking layers, 90 minutes to find.
Fixed by ignoring the spare NIC **by MAC** (names are unstable — that is the point), later
extended to talos03 and talos06.

**Three fixes were self-inflicted and caught by audit, not by me.** Adding `--disable-eviction`
to the control-plane drain covered 3 pods and missed the 41 CNPG instances on workers. Giving
MinIO `platform-data` created a priority inversion that left zot — which 11 apps pull from —
Pending behind it. The batch policy swept in the hourly etcd backup, demoting the one thing
that makes a bad move recoverable. A fourth surfaced during the real shutdown: draining workers
first killed Kyverno, and all three CP drains were then refused in **eight seconds**.

**What the move itself proved.** The MAC patches earned their keep immediately — talos01 and
talos06 were cabled into the wrong ports and stayed _dark_ rather than half-broken, a loud
failure instead of the silent one. 47 pods came up carrying `platform-data`, confirming the
one piece of reasoning that could not be tested beforehand. MinIO, zot and mimir self-healed in
dependency order with no intervention, where the rehearsal had needed hand-evictions.

**Cost, plainly.** A ~4h20m metrics gap (Alloy's backlog rejected as too old). zot's
`scene-engine` index.json truncated in the rehearsal, still truncated — the CP drains failed
again. `boomtime-postgres` has been deadlocked since rehearsal night and nobody noticed for a
week. I twice treated a CNPG `phaseReason` as live when it is stale text, and twice reported
a cause I had not verified: "the nodes are powered off, not miscabled" (our own ignore-patch
produced that symptom) and "boomtime will self-heal" (it had already failed to for seven days).

### 2026-11-05/06 — Nav v2: a CRD + operator replaces the Python sidecar, and two bugs that looked identical

**Commits:** 27 · **Scope:** `infrastructure/base/catalyst-nav/`, `infrastructure/base/themepark/`, `infrastructure/base/catalyst-websecure-ingress/`, `infrastructure/base/argocd/applications/`, `clusters/catalyst-cluster/`

**Filed:** `TALOS-ozfe` (+5), `TALOS-ge56` (+5)
**Closed:** none
**Carried:** `TALOS-ozfe.1` — `scripts/shutdown-cluster.sh` still powers off 3 of 5 nodes and reports success; do not use it for a real shutdown until fixed

The nav bar's links were dead to left-click while right-click "open in new window" worked.
That turned out to be **two independent bugs with one symptom**, and fixing the first did not
help. The auto-hide bar slid out from under a held pointer — a 1px jitter between mousedown
and mouseup moved it, so mouseup landed elsewhere and no `click` was ever synthesised. The
second was the hrefs: `//host/` is the same URL to a browser but reads as an _internal path_
to a host app's SPA router, so Grafana's `interceptLinkClicks` called `pushState` across
origins and threw after already calling `preventDefault()`.

Built `nav.catalyst.io/v1alpha1` (NavGroup/NavEntry) and a Go operator that watches
IngressRoutes and claims, reports status, and refuses a NavEntry whose `navGroupRef` names no
NavGroup — the typo-forks-a-group failure the CRDs exist to prevent. Then deleted the
duplicate: `build_nav.py` (374 lines), `discover.sh`, the `nav-discovery` sidecar, its RBAC
and `test_build_nav.py`. The operator is now sole producer of both the public manifest and a
per-identity one filtered by Authentik groups. Gate: public manifest byte-identical before and
after, 4891 B, verified live.

**What it cost, and what was found rather than built.** Standing up the operator took four
failures in a row that every gate passed — an unregistered Kustomization (the cluster dir is
_not_ globbed), a missing pull secret, an arm64 image on an amd64 fleet, and a 0400 cert the
runtime user could not read. Then the excision caused ~4 minutes of 502 on every themed host,
because it routed to a port that only existed in code the pinned image predated — and the
static file it would have fallen back to had just been deleted.

Separately: six ArgoCD apps had been in a **12-day revert loop**, Kyverno re-adding a
`lan-only` middleware that selfHeal kept stripping; and `task nav:test:envtest` had been
exiting 0 while skipping every envtest spec, so phase 2's webhook proof had never actually
run. Both found by reading evidence rather than trusting a green signal.

## Sessions

### 2026-10-29/30 — utarr: a Chrome extension for Youtarr, and a verification habit that hid a real defect

**Commits:** 48 (30 homelab · 18 `@catalyst-swiss-army-knife`) · **Scope:** `applications/youtarr/**`,
`infrastructure/base/{databases/mariadb-operator,utarr-dist,authentik-lan-outpost}/**`,
`docs/patterns/`, sibling repo `@catalyst-swiss-army-knife/src/applets/utarr/**`

**Filed:** `TALOS-nsdv`, `TALOS-8pbo`, `TALOS-hj2m`, `TALOS-no64`, `TALOS-ksu6`, `TALOS-6ii9`,
`TALOS-21tk`, `TALOS-73nv`, `TALOS-bw0e`, `TALOS-d3hi`, `TALOS-dtfw`
**Closed:** `TALOS-nsdv`, `TALOS-8pbo`, `TALOS-hj2m`, `TALOS-no64`
**Carried:** `TALOS-d3hi` (P1 — shared plaintext password **at tip** in a public repo; now parented
to `TALOS-tvaw`, which exists precisely because rotation tickets outlive their sessions, and this
one did for 26 days), `TALOS-dtfw` (metube/tubesync/MariaDB still open east-west), `TALOS-ksu6`
(the tubesync→Youtarr migration this session was opening the door for)

> Backfilled on 2026-11-25 — this session was never closed out and later entries were written
> above it. Placed in date order rather than at the top.

**Landed.** tubesync's 502s were SQLite WAL on NFS dying by SIGBUS (gotcha #67), so Youtarr
replaced it: `mariadb-operator` added to the `databases` namespace following the CNPG convention,
Youtarr deployed writing into the Plex library path, Authentik forward-auth in front, and a
BasicAuth-gated `/api/videos/download` route for a new **utarr** applet in the swiss-army-knife
extension (detect video/channel/playlist → one-click download or clipboard handoff). Distribution
is a self-signed CRX on a `utarr-dist` nginx host plus a Chrome enterprise policy — written up as a
reusable pattern in `docs/patterns/self-hosted-chrome-extension.md`.

**Found, not built — and this is the part worth reading.** Mid-session, SSO broke cluster-wide:
~2/3 of _fresh_ logins failed because the Authentik outpost keeps sessions in per-pod `/dev/shm`
and ran 3 replicas. I first blamed and "fixed" the wrong thing twice (`sessionAffinity`, then
Postgres env vars the binary never reads — its log said `using filesystem session backend` the
whole time); single-replica was the actual fix. Then a review of my own work found seven defects,
including two unhandled-promise bugs I had fixed in the popup and left in the options page, and a
caption that claimed "URL copied" on first paint because a boolean cannot express "not yet".

**Cost.** Two things stand out. I leaked two lines of private key material into the transcript —
`2>/dev/null` made a healthy backup look empty, and removing the suppression printed the key body;
full rotation followed, and the rule now is to verify a key restore by checksum, never by printing.
And **every** live verification of `utarr-dist` used `curl -sk`, which skips exactly what Chrome
enforces — the host was missing its exact SAN the entire time and no check could have shown it
(gotchas #60, #61). A reviewer also claimed the Cilium keys in public history were still live by
inferring from commit messages; comparing fingerprints showed they were already rotated, which is
why `TALOS-bw0e` is P1 and not P0. The residual defect there is real: `.gitleaks-baseline.json`
redaction **fails open** — it strips `RSA` plus its trailing space and keeps the body.

### 2026-10-19/20 — Four error sources removed, and a fork that OOMKilled the exporter it fixed

**Commits:** 14 · **Scope:** `infrastructure/base/{security,monitoring,argocd}`, `applications/arr-stack/base`
(this session also landed 13 commits in `../logAIrr` and 1 in `../dungeon-library`)

**Filed:** none
**Closed:** `TALOS-qzbh.8`, `TALOS-qzbh.8.1`
**Carried:** `TALOS-qzbh.7` (sabnzbd — a fresh census this session confirms it still live at ~480/h, and with the big three now fixed it is the largest genuinely unaddressed source) · `TALOS-zpoa` (version-checker non-semver tags — read gotcha 43 before starting it, `match-regex` cannot do what it looks like it does)

Four sources of cluster error volume were removed at the cause. **falcosidekick Discord
output off** (74,383 lines/day, 24% of all cluster errors — configured but unset, the
ExternalSecret retained). **falcosidekick-ui retired** (~168,000/day across 3 signatures):
its redis was OOMKilled, RediSearch index went with it, and the UI only calls `CreateIndex`
at process start, so it 500'd on every POST for **24 days** while staying 1/1 Running —
because its `/healthz` never touches redis. Scaling to zero would **not** have worked;
falcosidekick keeps POSTing and Flux rescales. **kometa `show_missing: false`** plus an Alloy
stage (5,252/day, of which 63 signatures were film titles matched only because `terror`
contains `error`). **kube-controller-manager** reflector loop, closed above.

The best find came from a sub-agent and was a one-line workload bug, not rule tuning:
`pg_isready` with no `-p` resolves which cluster to talk to via a Perl wrapper that calls
`getpwuid`, which opens `/etc/shadow` on every probe. 18 execs/min = **25,919 Falco alerts a
day, 49% of all alert volume**, from two probes. Proven by positive control, by a decisive
experiment (`-p 5544` → 0 events, same command without `-p` → one per call), and by a natural
control: the identical image digest elsewhere emits zero because its probe already passes
`-p`. Fixed in `../dungeon-library`. A Go-toolchain Falco exception (19,221/day) was scoped
by exepath, deliberately **not** by absence of k8s metadata — that was the easy fix available
and would have blinded the rule to every dind-launched container.

**The expensive part was version-checker, and it is worth reading before touching it.** Three
client bugs make every host without a dedicated client resolve zero tags — so ~117 containers
were silently not version-checked, which is the exporter's entire purpose. Fixing them took a
sample from 2/14 to 14/14 resolved **with no credentials at all**, which also disproves the
long-standing comment claiming this was a private-registry auth gap. But shipping that fork
**OOMKilled the exporter twice** (exit 137, first in 7 s, then in 5.5 min) because making the
lookups work exposed two more defects: a goroutine per tag, and a manifest fetched for every
cosign `.att`/`.sig` artefact before `pkg/version/filters.go` throws them away (953 of
kedacore/keda's first 1,000 tags). I reverted to upstream in between rather than leave a
crashlooping exporter — before the patch it under-reported, during it, it reported nothing.
Five fixes now live; patch and tests are not in this repo, see the deployment comment.

Costs and mistakes, plainly. I twice diagnosed the OOM wrong before profiling it (blamed ghcr
rate limiting, which self-settled; then assumed the worker pool sufficed) — only a heap
profile of the real workload settled it, and gotcha 44 is why. I "restarted" the KCM leader
with `kubectl delete pod` and it did nothing at all (gotcha 42). I told the user a census run
had finished when it had failed and exited 0 anyway (gotcha 47). The Falco exception is
validated and live but **not yet confirmed firing** — no CI build has run since. The
redirect-STDOUT rule (7,204/day) was deliberately left alone.

### 2026-10-14/15 — logs got a ServiceName, and that exposed a backup that had not worked in 31 days

**Commits:** 16 · **Scope:** `infrastructure/base/monitoring/`, `scripts/mega-log-analysis/`, `infrastructure/base/infra-control/`, `infrastructure/base/authentik/`, `dev/`

**Filed:** `TALOS-qzbh` (+34 children), `TALOS-tg53`, `TALOS-tvaw`, `TALOS-n0wb`, `TALOS-7e6j`, `TALOS-atkc`, `TALOS-woqh`, `TALOS-a1fm`, `TALOS-7e8z`, `TALOS-0lka`
**Closed:** `TALOS-suxd.1`–`.5`, `TALOS-suxd.10`, `TALOS-7e6j`, `TALOS-qzbh.2.1`, `.2.2`, `TALOS-qzbh.3` (+8 leaves), `TALOS-qzbh.4` (+4 leaves)
**Carried:** `TALOS-tvaw` (P1 — six exposed credentials, now grouped; `TALOS-tmqq` is `minio123` in a PUBLIC repo), `TALOS-qzbh.1` (Phase 0, the hard gate), `TALOS-n0wb` (fchat has no ScheduledBackup; the fix is in a sister repo), `TALOS-suxd.7` (Loki deletion, on operator hold pending UI review)

Tempo is gone; traces go to ClickStack. Then the actual unlock: ClickStack logs had no OTel
Resource, so `ServiceName` was empty on **99.65%** of rows. Fixing that (`TALOS-7e6j`) took
coverage to 100% across 93 services and made per-service error attribution possible for the first
time — which is what the rest of the session is built on.

Built `scripts/mega-log-analysis/` (modelled on `dev/helm-values-lint/`, own `dev:logs:*`
namespace, mandatory `selftest`) and opened `TALOS-qzbh` from its artifacts: 17,450 err/h across
51 services, but the top 30 real signatures cover 89%. Three services fixed. **traefik** was 24% of
all cluster errors from one half-finished disable — `catalyst-llm@db47d6c` commented out the
sillytavern Deployment and left its two IngressRoutes behind, so Traefik resolved a dead Service
~3,000×/h for a month. **goldilocks** (1,808/h) was removed entirely rather than given the RBAC it
wanted; all 94 VPAs it produced were `updateMode: Off`, so nothing acted on them and the VPA stack
went with it.

**The find that justifies the whole campaign:** zipline's postgres logged 698/h, and it was WAL
archiving dead since Sep 14 — while base backups reported `completed` **daily**. The two fail
independently; only one is visible. A base backup without its WALs cannot reach consistency, so a
month of "successful" backups was almost certainly unrestorable. Auditing the fleet then found
`whisparr` (18 archive failures) and `bt-radar` (never archived a single WAL), both reporting
healthy, and no alert anywhere on `ContinuousArchiving: False`.

**What it cost.** I leaked the HyperDX ingestion key by dumping a pod's env (`TALOS-7e8z`, rotation
still outstanding). I claimed kernel-capture was fixed when the change had gone into the wrong Alloy
release, and only the audit caught it. `alloy validate` gave a false green on a broken OTTL
statement. I nearly reported phantom log loss from comparing a sliding window against a bucketed
one. My own tool's classifier was wrong twice — 31.4% → 40.7% → 46.3% misclassified — both times
found by dry-running it, not by its selftest; and its idempotency had never worked at all, because
`bd search` only matches titles. Three "breakages" during the goldilocks removal turned out to be a
Flux dependency cascade, a Postgres deadlock, and a dying pod's last log lines.

**Closed out, then kept going.** `TALOS-tg53` got its durable half: four CNPG alerts plus a
kube-state-metrics `customResourceState` entry for the Cluster condition. The signal is the WAL
**backlog**, not the clock — every time-based alternative pages forever on the four clusters here that
are legitimately idle. Replaying the expression over the real outage returns exactly one series
(zipline, 2900→2923) and nothing for the other 21, including both near-miss shapes. The audit also
**retracted two of my own findings**: whisparr and bt-radar looked broken only because I had queried
replicas, and `pg_stat_archiver` on a replica is meaningless. Deliberately not shipped — a "no recent
backup" alert, because both metrics that should answer it are dead on the plugin path.

Then `TALOS-tvaw`, grouping the scattered rotation tickets. The search is noisy: "rotation" here also
means VPN **server** rotation and **certificate** rotation, and a first pass caught 50 tickets
including memory leaks and a mermaid chore.

### 2026-10-13 — Haven + openGym shipped; ArgoCD got SSO, and its RBAC turned out to be dead

**Commits:** 4 · **Scope:** `applications/haven/`, `applications/opengym/`, `clusters/catalyst-cluster/`, `infrastructure/base/argocd/`, `infrastructure/base/authentik/`

**Filed:** `TALOS-yxtx` (epic) + `.2z1r`/`uzss`/`2wgp`/`ymrl`, `TALOS-87bw`, `TALOS-pa0z`, `TALOS-o1sb`, `TALOS-6j4p` (epic) + `TALOS-xr14`/`fzt7`/`340i`/`17hl`
**Closed:** `TALOS-2z1r`, `TALOS-pa0z`
**Carried:** `TALOS-xr14` — hot-ones cutover, **leaves `prune` disabled on `arr-stack-private` while in flight**. `TALOS-o1sb` (dead Helm value paths — 3rd instance, wants a CI check). `TALOS-87bw` (outpost race hits every future forward-auth app).

Two self-hosted apps landed: **Haven** (Discord replacement) at `haven.talos00` and **openGym**
(gym tracker) at `opengym.talos00`, both digest-pinned, neither needing Postgres — Haven is SQLite,
openGym is JSON files, so each is one local-path PVC and one Deployment. **ArgoCD got SSO** via
native OIDC against Authentik, which it had never had: it was absent from the Authentik app list
because no provider had ever existed for it, not because anything regressed.

The valuable half is what was **found, not built**. `clusters/catalyst-cluster/` is **not
auto-discovered** — `flux-system` points at `./clusters/catalyst-cluster/flux-system`, whose
kustomization enumerates every `../<app>.yaml` explicitly, so the first commit's two Kustomizations
were inert. That surfaced only by reconciling and then asking for the objects; `flux-system` applied
the new revision perfectly while `get kustomization haven opengym` returned NotFound. Worse,
`spec.values.rbac` on the argocd HelmRelease is a **dead value path** — the chart reads
`configs.rbac` and has no top-level `rbac` key at all, so `policy.csv` and `policy.default` have
rendered **empty** for as long as that block existed: the six `role:org-admin` rules and
`g, admin, role:admin` were never in effect. It stayed invisible because ArgoCD special-cases the
local `admin` account and bypasses RBAC, and admin was the only account in use. SSO is what would
have made it bite — an OIDC user matches no rule and, with `policy.default` empty, authenticates
successfully into a permissionless UI.

Both new hosts also **404'd behind forward-auth** on first deploy: the outpost union's `!Find`
entries were silently dropped because the union blueprint applied ~100ms after the provider
blueprints and the applies are async, so the providers had not committed. Providers existed; the
union held `irc: True, haven: False, opengym: False`. Two upstream traps were avoided only by
reading the images rather than the READMEs — Haven self-signs TLS and serves HTTPS itself unless
`FORCE_HTTP=true`, and openGym's nginx defaults `RESOLVER` to Docker's `127.0.0.11`, which in
Kubernetes does not fail fast but **hangs every `/api` call until it times out**. openGym therefore
runs api+web in one pod with `BACKEND=127.0.0.1`, bypassing resolution entirely rather than
hardcoding a CoreDNS IP that can rot.

One deliberate design split worth keeping: forward-auth gates **browser UIs only**. `/api`,
`/socket.io` and `/uploads` are excluded at priority 100 with no middleware, because Haven ships
desktop and Android clients and openGym has a paired mobile app using Bearer tokens — none of which
can follow a login 302.

**hot-ones was then extracted** out of the `arr-stack-private` app into its own ArgoCD Application
(`TALOS-6j4p`), still deploying into `media-private` — an ownership change, not a namespace move,
because `STASH_URL` is the bare service name `http://stash:9999` and `STASH_API_KEY` comes from a
Secret owned by `scene-engine`, neither of which crosses a namespace. The hazard: `arr-stack-private`
runs `prune: true` with foreground propagation, so removing the directory unguarded would have
deleted a 50Gi NFS PVC, a 5Gi one and the CNPG cluster. Guarded by disabling prune **in git** — the
first attempt was a `kubectl patch`, which would have been reverted within ten minutes because that
Application is itself Flux-managed. Adoption was verified byte-identical first and the pod came
through with **0 restarts and 33d uptime**.

Two things there were misdiagnosed before being checked properly. The `Tiltfile` was **not** broken:
`deploy/k8s/local` and `deploy/k8s/base/immich` both existed in `HEAD` the whole time. What existed
was a half-finished, uncommitted `deploy/k8s` → `k8s` move — 25 worktree deletions plus an untracked
copy with `immich/` dropped — which made the working tree lie about git. Finished properly (rename
detection gives `R100` on all 9 carried manifests), with immich removed deliberately rather than by
accident. And the ESO `ignoreDifferences` list copied from `arr-stack-private` is **incomplete**:
ESO also defaults `remoteRef.nullBytePolicy` and `target.deletionPolicy`, so three ExternalSecrets
sat OutOfSync until both were exempted (`TALOS-go7p` for the same latent gap upstream).

### 2026-09-30/10-01 — GPU plane rebuilt: fleet placement, streamed weights, and the Mac out of the loop

**Commits:** 16 here + 2 in `catalyst-operator` · **Scope:** `infrastructure/base/aws/`, `infrastructure/base/gpu-inference/`, `infrastructure/base/kyverno-policies/`, `infrastructure/base/aws-providers/`, `scripts/`

**Filed:** `TALOS-5drv` (epic) + `.1`/`.5`/`.6`/`.7`, `TALOS-x1sb`, `TALOS-5mfc`, `TALOS-rzjx`, `TALOS-hnod`, `TALOS-msb0`, `TALOS-tt0c`, `TALOS-46y0`, `TALOS-vuf5`, `TALOS-fwl9`
**Closed:** `TALOS-rkg0`, `TALOS-i91u`, `TALOS-5drv.2`, `TALOS-5drv.3`, `TALOS-5drv.4`, `TALOS-tt48`, `TALOS-osxr` (duplicate)
**Carried:** `TALOS-x1sb` — Level 2 is committed but disarmed, and arming it is the gate on `5mfc`/`rzjx`/`5drv.5`. `TALOS-hnod` has uncommitted, unreviewed agent work in the tree.

The XGPUInstance API now takes a HuggingFace repo id and derives everything from it: the
S3 cache prefix, and on a cold boot a seed-on-miss that pulls from HF once and writes S3
for every box after. `tensorParallelSize` is derived at boot from `nvidia-smi` rather than
asserted (a pool spanning 1-GPU and 4-GPU shapes has no single correct value), weights now
stream from S3 straight into VRAM via vLLM's bundled Run:ai Model Streamer, and the bare
`Instance` became `LaunchTemplate` + **EC2 Fleet** so AWS can pick whichever instance-type
pool has capacity. `/cache` moved to the instance's local NVMe, which deleted the EBS
volume, both placement fields and a monthly charge.

That last one was forced, not chosen. The rig would not launch: spot refused in
us-west-2a, then 2d, then on-demand refused **region-wide** in us-west-2 and again in
us-east-2, before us-east-2c opened on its own. The zone pin existed only because an EBS
cache is zone-scoped — and AWS's own remediation text is to stop naming a zone. One rig
did finally run (`i-07c9140f294b30ed9`) and proved the NVMe path before being torn down
during the cold weight pull. **Nothing has yet served a token end to end**; the Fleet path,
the TP derivation and the streamer are all committed but unexercised. Cost for the whole
session was about **$0.75**.

Found rather than built, in rough order of nastiness. `terminateInstances` on an EC2 Fleet
**defaults to false**, so at the default, deleting the XR would have left a GPU box billing
with nothing tracking it. The demand plane's central mechanism **cannot work**: EndpointSlice
validation rejects loopback, so `gpu-broker` could never have written an SSM tunnel's
`127.0.0.1`, `addressType: FQDN` is unimplemented by any core component, and there was no
tunnel Pod anywhere — which retroactively justified deferring scale-to-zero. `ollama.talos00`
**hung for 8s and returned nothing**, because the interceptor dutifully held every request
for a gateway pinned at 0 replicas that could never report Ready; it now 503s in 23ms.
`httpscaledobject.yaml` targeted an API deleted upstream on 2026-09-30. ComfyUI **never ran**
on the 2026-09-28 235B POC — its image is a 404 in GHCR and the `docker run` is wrapped in
`|| true`, so a success was reported for something that never started. And spot turned out
not to be cheaper: its price is capped at on-demand, and in the only AZs with capacity the
discount was **0.0%**.

Two mistakes of mine worth recording. I removed the KEDA HTTP add-on HelmRelease when only
the nginx proxy it was scaling was meant to go — reverted; KEDA core is load-bearing for
three unrelated workloads (`openscad`, `boomtime`, `crossplane-demo`). And deleting an alert
left a PrometheusRule group with `rules: null`, which passed yamllint **and** the
`kube-validate` hook and then stalled the entire kustomization on Flux, silently taking an
unrelated prune with it. That gap is now `TALOS-msb0`.

Also landed: a one-rig-at-a-time Kyverno guard (armed and verified live — a
`ValidatingAdmissionPolicy` provably cannot count sibling CRs), one home for the endpoint
contract that had been copy-pasted into four code locations across two repos, and colocated
[`architecture.md`](infrastructure/base/aws/architecture.md) +
[`ROADMAP.md`](infrastructure/base/aws/ROADMAP.md) carrying the three-level design.

### 2026-09-26/27 — SOTA GPU inference node: mesh, the quota fight, interactive SSM

**Commits:** ~15 (this session; a concurrent session added ~10 more) · **Scope:** `infrastructure/base/{aws,aws-redteam,aws-providers,mesh,namespaces}`, `scripts/`, `tests/gpu-inference/`, `clusters/catalyst-cluster/`

**Filed:** `TALOS-iymy` (epic), `TALOS-x9db` (epic), `TALOS-nxt4`
**Closed:** none by this session (the concurrent session closed `TALOS-a8vo.7`)
**Carried:** `TALOS-iymy` (pick up here — 235B model seeding to S3 in-flight at close), `TALOS-x9db` (images→Zot), `TALOS-nxt4` (GPU quota), `TALOS-3hjh` (XGPUInstance correctness), `TALOS-lq5y` (scoped IAM: phase-1 user created, cutover carried), `TALOS-a8vo.4` (P0, partly remediated)

Shipped **interactive SSM access** for the AWS boxes (`ee67bd57`): `instanceProfileName` on XInstance/XGPUInstance + a `catalyst-ssm` profile + an `ssm-jump` picker pod — a real off-net shell, no inbound, no key. Also ran the deferred **true-cold external pentest** from a real AWS vantage; it confirmed the host-spoof exposures were live (argocd apex→200, tautulli `/api`→200, `:8443` WAN-forwarded). The concurrent session remediated from that evidence — `a8vo.7` closed, `a8vo.4` `lan-only` fixes landed; `a8vo.4` stays P0-open for the entrypoint-default finish.

Opened the big effort **`TALOS-iymy`**: a SOTA GPU node — Qwen3-235B-A22B-GPTQ-Int4 (official, ungated) on vLLM TP4 + ComfyUI sharing a us-east-2 `g6e.12xlarge` (4× L40S, 192GB), on a self-hosted Headscale mesh. Landed Phase 0 (`dd92f4c7`: XGPUInstance `ami`/`cacheSnapshotId` fields, `catalyst-gpu-seeder` IAM, us-east-2 model bucket), Phase 1 (`29f0a5e8`: Headscale live + WAN-reachable at `headscale.knowledgedump.space`, join key in secret `mesh/headscale-join-key`), and a pytest acceptance suite (`150f7d0d`: `tests/gpu-inference/`). A seeder EC2 is streaming the ~123GB model into us-east-2 S3 at close.

**The quota+capacity fight was the hidden cost.** g6e/L40S spot is dry in us-west-2 (placement score 1/10): the 32B/14B test-rig launches (`874f1a91`, `014bb205`) died on `InsufficientInstanceCapacity`, and only g5.xlarge/A10G + Qwen3-14B actually served (verified over SSM before teardown). The new `scripts/aws-gpu-report.sh` (`2dbb143f`) found us-east-2 is the one region with both quota and g6e.12xlarge spot capacity — which moved the whole plan there. `TALOS-nxt4` tracks the ask; on-demand G/VT went 0→48, spot to 32/48.

**Found, not built (the costly lessons):** upjet provider-aws rejects `resolve:ssm:` AMI aliases (needs a concrete region ami-id) and the DL GPU AMI needs a ≥75GB root; the dual-layer **S3→EBS cache never actually worked** (instance role had no S3 read → `s5cmd` AccessDenied → `set -eu` aborted before vLLM; the "successful" 14B run had silently bypassed S3 via HF-direct); and bulk HF→S3 must run on an in-AWS EC2, never the on-prem cluster (123GB over the home uplink = hours). Caught pre-build: `mac-sdlc-node` had no `.dockerignore`, so the ComfyUI image would have baked a 32M host-venv into public GHCR — added one. Cost: several short EC2 launches (~a few dollars), all torn down/self-terminating; only the ~$0.34 seeder + ~$3/mo S3 remain. No GPU is billing. Mid-effort reversal: dropped the EBS-snapshot pre-seed from the MVP (same-region S3→EBS at boot is ~1-2 min) — snapshot is now Phase 4.

### 2026-09-25/26 — Three silent failures found by reading the alert list

**Commits:** 22 · **Scope:** `infrastructure/base/{security,aws,analytics,traefik,forgejo-runner,themepark,monitoring}`

**Filed:** `TALOS-uy6a`, `TALOS-eecg`, `TALOS-soub`, `TALOS-cdec`, `TALOS-z16b`, `TALOS-c4l1`
**Closed:** `TALOS-a8vo.1` (P0), `TALOS-kb2f` (P1), `TALOS-1gp`, `TALOS-a83x`, `TALOS-3g8f`, `TALOS-2o6e`, `TALOS-y7qg`, `TALOS-0jx`
**Carried:** `TALOS-a8vo.4` (P0 — Host-spoof reaches everything; the exemption inventory is the safe first half), `TALOS-uy6a` (analytics injects nothing), `TALOS-eecg` (the class behind two of today's outages)

Three things had been broken for days while every dashboard looked fine, and all three were
sitting in the firing-criticals list unread. **CrowdSec had ingested no cowrie logs for 94
hours** — the tail does not survive kubelet log rotation without `poll_without_inotify`, and it
was the only container source missing it, so the honeypot contributed zero bans while attacks
landed and were written to disk unparsed. **boomtime served a bare 404 for five days** because
two Traefik plugin keys differed by one capital letter (`rewritebody` vs `rewriteBody`); Traefik
logged `Plugins loaded.` with five plugins, silently dropped the sixth, and disabled every router
referencing it. **falcosidekick-ui errored every few seconds for five days** showing `1/1 Running,
0 restarts` — its redis OOMed, and with no persistence the RediSearch index went with it, which
the UI only creates at startup.

The AWS work produced the sharpest lesson. An ExternalSecret named a 1Password item that never
existed (`aws-crossplane`; the credentials are `aws-credentials`), so the ProviderConfig had no
credentials for 33 days and every AWS managed resource sat `SYNCED=False`. **That broken
credential was acting as an undeclared brake.** Repointing it — a one-string fix — immediately
began creating real infrastructure nobody had reviewed: caught before either `g5.xlarge` launched
(`vllm-8b` is on-demand, ~$1/hr), after a 200 GB gp3 volume had already been created. The POC GPU
stack is now switched off via the kustomization's own "file = on-switch" idiom, and both claims
still carry `vpc-REPLACE-ME`, so they could never have come up anyway.

Costs, stated plainly. Two tickets' premises were wrong and so was my own advice: `TALOS-a83x`
claimed the 7 d TTL was unreachable (it is applied — measured 7.0 d) and I recommended setting
`allkeys-lru` before checking that it was already set. Deleting the "orphaned" PVC in
`TALOS-y7qg` **re-broke the UI minutes after I documented that exact failure class** — no pod
mounted it, but the StatefulSet still owned it via `volumeClaimTemplates`. And the new Falco
test false-passed on its first run, matching a pre-existing breach event and reporting "fired in
0s", then failed for a second reason that was also mine: a 63 ms node-vs-workstation clock skew.

`TALOS-a8vo.1` (P0) turned out to be already remediated and was closed with live proof rather
than on the ticket's word. Its sibling `TALOS-a8vo.4` is the carried P0 and the surface has grown
since it was written — a broader sweep now counts 182 of 263 routes without `lan-only`/auth.

### 2026-09-19 — Docs as projection: the tool, the sections, and what grounding found

**Commits:** 25 (+98 files uncommitted for one review pass) · **Scope:** `dev/docs-generator/`, `docs/**`, `infrastructure/base/security/**`, lint config

**Filed:** `TALOS-f0sd.1`–`.11`, `TALOS-0n61`, `TALOS-0l0m`, plus the `websecurelan` and honeypot-test bugs
**Closed:** `TALOS-hadr` (E1 linter), `TALOS-f0sd.2` (config-driven artifacts)
**Docs touched:** every section — frontmatter 12/91 → 42/91; 8 nav tables now generated; `pihole-ha-pattern.md` → `infrastructure/base/pihole/README.md`
**Carried:** `TALOS-f0sd.1` slice 4 (model renames), `.9` (derive grouping_roots), `.11` spec landed but corpus split open

**Broken links 120 → 0.** 93 of the original 120 were in six hand-maintained nav tables whose
targets had been _deleted_, not moved — so generation was the only correct fix. The rest were
one-offs. `docsgen` grew from a linter into a generator: config-driven artifacts, scoping,
marker regions, a strategy registry, and a pre-write gate that makes it structurally impossible
to emit a document its own linter rejects.

**What grounding found was worth more than what got built.** Verified, not inferred:
`websecurelan :8443` is WAN-forwarded while its manifest states the opposite (one of two
isolation layers gone); `svc/traefik` is ClusterIP, so six docs asserted a VIP it cannot hold;
`arr-stack` claimed no shared Postgres while running a 3-instance CNPG cluster; a Velero restore
command that matches nothing and _reports success_; two Taskfile tasks invoking a deleted
script; a honeypot security suite that had been globbing a path that stopped existing — its
`assert cnps` guard is the only reason it failed loudly instead of passing green.

**Four instances of one pattern: a reference validated for shape but never existence.** Bare
`covers:` slugs were checked; `path:` covers were trusted unconditionally; ticket IDs were
regex-only; and file-valued `path:` covers were _half-wired_ — moving the colocation verdict
while contributing nothing to staleness. That last one punished precision: nine covers naming
the exact file that invalidates a doc, four of them `configs/talconfig.yaml`, all inert.

**Cost.** Three fixtures cured their own defects by naming the literal they were meant to omit.
Two rules were tautologies. The anti-vacuity gate contained the bug it existed to catch
(`"10 components"` contains `"0 components"`). Eight golden files were silently untracked behind
a blanket `*.txt` gitignore. None of it was visible as failure — everything reported success.

<!-- /closeout:sessions -->

---

<!-- closeout:gotchas -->

## Standing gotchas

Durable lessons. These **survive archival** — when a session entry is archived, any lesson
worth keeping is distilled up into this list first. Fuller detail lives in
`infrastructure/base/security/README.md` and in file-level comments.

1. **Never verify a detection control by checking an intermediate field.** The honeypot
   tripwire was blind three times in 24 h; each fix checked the field it had just changed.
   `container.name` resolving to a 12-hex container ID is a _broken_ state and is **not null**,
   so a null-check sails past it. Fire the rule; see the alert arrive.
2. **`kustomize build` passing is not validation for a HelmRelease.** It never reads the
   chart's `values.schema.json`. Use `helm template`. Two separate bugs shipped through that gap.
3. **A kustomization's `namespace:` silently rewrites the namespace in your manifest.** No
   error, green reconcile, resource in the wrong place.
4. **The honeypot namespace has a strict egress quarantine** that blocks the apiserver. That is
   correct — move your pod, don't widen the policy.
5. **The Traefik CrowdSec bouncer is fail-closed.** Breaking its TLS or LAPI reachability takes
   down _every_ HTTP route, and Traefik pods stay Ready while it rejects traffic.
6. **`cscli decisions list --scope range` silently returns nothing**, and a negative duration
   means _expired_, not active. Parse `-a -o json`.
7. **`title:` must never appear in markdown frontmatter here.** Verified against the repo's
   pinned markdownlint 0.41.1: it silently disables MD041 _and_ turns every existing H1 into an
   MD025 duplicate-heading error. Frontmatter itself is fine — front matter is stripped before
   parsing, so `---` before the H1 does not trip MD041.
8. **`task lint` is already red** — `prettier --check .` fails on 611 files. Any new gate wired
   into `dev:ci` is born ignored. Scope new checks to their own regions and land enforcement
   separately.
9. **`mise` exports a global `GOROOT`.** Inherited into the flake shell it makes the flake's `go`
   drive a _different_ toolchain: `compile: version "go1.22.1" does not match go tool version
"go1.26.7"`. The flake's shellHook now `unset GOROOT`; also `GOWORK=off`, or a parent
   `go.work` drags sibling workspace modules into the build.
10. **A grouping directory with no `kustomization.yaml` is the CORRECT pattern**, not a defect —
    its children are each their own component. The actual smell is the inverse: one slug wrapping
    many nested kustomizations, which makes "component = directory = doc home" untrue.
11. **A check that reports success is not a check that ran.** Every significant defect this
    session reported green: a dead glob with 4 collected tests, an untracked golden, a rule
    searching text containing its own needle. Verify the check _fires_, not that it passes.
    `[enforced: mutation proofs required on every new spec]`
12. **`git ls-files` and the filesystem disagree, and docsgen uses both.** `components` stats
    the disk; `lint` walks git. An untracked README is documented in one command and
    non-existent in the other. `[unenforced — TALOS-f0sd filed]`
13. **Prettier dedents YAML inside fences.** Running it repo-wide breaks snippets deliberately
    indented to show where they slot into a parent manifest. Scope it to files you edited.
    `[unenforced]`
14. **The pre-commit chain did not block until 2026-09-19.** The beads wrapper discarded
    lefthook's exit code, so every failing job passed silently — `markdownlint` had never once
    run. `[enforced: exit code now propagated; proven both directions]`

15. **A "plugins loaded" line is not proof your plugin loaded.** Traefik cannot hold two
    plugin keys differing only by case: it loaded five, silently dropped `rewritebody` in favour
    of `rewriteBody`, and disabled every router referencing the loser. The only symptom was a
    404 on a healthy app. Check the loaded list against what your middlewares reference.
16. **A dependency restarting under a live consumer leaves the consumer Running and broken.**
    falcosidekick-ui creates its RediSearch index only at startup, so a redis restart orphans it
    permanently while both pods stay `1/1 Ready, 0 restarts`. Compare pod ages before trusting
    health. (`TALOS-eecg`)
17. **"No pod mounts it" does not make a StatefulSet PVC safe to delete.** The StatefulSet still
    owns it through `volumeClaimTemplates`; deleting the claim forces a pod replacement. Check
    ownership, not just mounts.
18. **A broken credential is an undeclared brake.** While an ExternalSecret was unresolvable,
    every AWS resource in git sat `SYNCED=False` — not because anyone decided against them, but
    because they could not act. Fixing the credential starts creating them. Review intent before
    restoring credentials that have been broken a long time.
19. **CrowdSec file tails do not survive kubelet log rotation** without
    `force_inotify` + `poll_without_inotify`. The agent stays Running and its metric stays
    frozen at the last pre-rotation value, which reads as "quiet", not "broken".
20. **Event timestamps come from the node's clock, `t0` from yours.** A genuinely fresh event
    can timestamp _before_ the action that caused it (measured: 63 ms). Any test comparing the
    two needs a skew tolerance, or it will report a working control as blind.

21. **`quota` is not `capacity`, and GPU spot capacity is region-specific.** us-west-2 g6e/L40S
    spot is dry (placement score 1/10) even with quota granted — launches fail
    `InsufficientInstanceCapacity`. Check `scripts/aws-gpu-report.sh` (score **and** quota per
    region) before choosing a region or launching; as of 2026-09 us-east-2 is the one with both.
22. **upjet provider-aws rejects `resolve:ssm:` AMI aliases** — pass a concrete region-specific
    `ami-` id (make it a spec field, since it changes per region). Separately, the AWS Deep
    Learning GPU AMI's root snapshot is 75GB, so the root volume must be ≥75GB or the instance
    fails `InvalidBlockDeviceMapping`.
23. **Bulk model staging (HF→S3) must run on an in-AWS EC2, never the on-prem cluster.** The
    download is fast anywhere, but uploading ~123GB to S3 over the home uplink takes hours. An
    EC2 in the target region does HF→S3 (and S3→EBS) on the AWS backbone in minutes.
24. **`kubectl apply --dry-run=client` does not validate CRD schemas.** The `kube-validate`
    hook uses it, so a PrometheusRule with `rules: null` passed both it and yamllint (null is
    valid YAML), then failed Flux's server-side apply. Use `--dry-run=server`. Same family as
    gotcha 2.
25. **A Kustomization that fails on one object stops applying everything else in it.** The bad
    alert above silently took an unrelated prune with it. One malformed field blocks the whole
    directory, so a failing reconcile is never "just that one resource".
26. **Crossplane v2 ships provider managed resources INACTIVE.** 339 MRDs exist here and the
    activation policy enables ~21, so `kubectl api-resources` showing five ec2 kinds does **not**
    mean the provider lacks the rest — check `kubectl get mrd`. Without activating a kind, a
    composition referencing it renders something the API server will not serve and every claim
    sits `Synced=False` forever.
27. **upjet refuses immutable-field replacement.** Changing `region`, `vpcId` or an EBS volume's
    AZ leaves the MR stuck at `Synced=False` with "requires replacing it", not self-healing.
    Delete the dependent MR first, then the parent. Runbook: `TALOS-vuf5`.
28. **Spot is not automatically cheaper, and quota is not capacity.** Spot price is capped at
    on-demand: measured 2026-10-01, `g6e.2xlarge` spot in us-west-2b/2c was $2.2421 against a
    $2.24208 on-demand list — a 0.0% discount for full interruption risk — and the only AZs
    showing a real discount were the ones that refused capacity. G/VT quota is also a per-REGION
    vCPU ceiling, never per-AZ.
29. **EndpointSlice validation rejects loopback addresses**, and `addressType: FQDN` is
    implemented by nothing. So a tunnel terminating on `127.0.0.1` can never be a Service
    backend — it needs a Pod in the path. This invalidated the whole `gpu-backend` design.
30. **Reported GPU memory is below the marketing number.** An L40S reports 45776 MiB = 44.7 GiB,
    not "48 GB"; an A10G 22.4 GiB, not 24. Budget KV cache against `describe-instance-types`,
    not a datasheet.
31. **`terminateInstances` on an EC2 Fleet defaults to `false`.** Left at the default, deleting
    the XR leaves the instances running and billing with nothing tracking them.
32. **`clusters/catalyst-cluster/*.yaml` is not auto-discovered.** The `flux-system` Kustomization
    points at `./clusters/catalyst-cluster/flux-system`, whose kustomization enumerates every
    `../<app>.yaml` **explicitly**. A file dropped in the parent directory is a silent no-op — no
    error, no drift, `flux-system` reports the new revision applied, and the app simply never
    deploys. Verify a new Kustomization by asking for the object, not by a green reconcile.
33. **A Helm value at a path the chart does not define is silently ignored.** Third occurrence
    (tempo ran unrequested, mimir's nginx block never applied, and argocd's `rbac` sat at
    `spec.values.rbac` when the chart only reads `configs.rbac` — so its RBAC policy was empty for
    as long as the block existed). The tell: sibling keys in the **same live ConfigMap** hold chart
    _defaults_ while the keys you declared are empty. Diff `spec.values` top-level keys against
    `helm show values <chart> --version <v>`. `[unenforced — TALOS-o1sb filed]`
34. **Authentik's outpost-union `!Find` resolves at apply time and silently drops a provider that
    has not committed yet.** The blueprint reports success and the app answers **404** behind
    forward-auth. Separate an outpost fault from a routing fault with a no-middleware route: if
    `/api` returns the app's own 200 while `/` returns 404, routing/TLS/Service are fine and the
    fault is entirely the union. Fix by re-applying the union blueprint via the Importer
    (`BlueprintInstance.apply()` does not exist; `tasks.apply_blueprint()` raises
    `CurrentTaskNotFound` outside a worker). `[TALOS-87bw]`
35. **A CNPG base backup succeeding tells you nothing about WAL archiving.** The two fail independently and only the backup is visible: zipline reported `completed` backups daily for a month while archiving had been dead since Sep 14, and a base backup without the WALs written during it cannot reach a consistent recovery point. `Cluster.status.lastSuccessfulBackup` is **not maintained** by the plugin-barman-cloud path — it reads `<none>` seconds after a backup the same cluster reports as `LastBackupSucceeded: True`, and is `<none>` or months stale fleet-wide. Check the `ContinuousArchiving` condition and `pg_stat_archiver`, never that field. `[TALOS-qzbh.4, TALOS-tg53]`
36. **Archive directory mtimes cannot tell "broken" from "idle".** `archive_timeout` only forces a segment switch when there has been WAL activity, so a genuinely idle database legitimately archives nothing for weeks and looks identical to a broken one. `pg_stat_archiver` separates them: `failed_count` plus a current WAL only one segment past `last_archived_wal` means idle; a non-zero `failed_count` or an empty `last_archived_wal` means broken. Three of four "stale" clusters were fine. `[TALOS-tg53]`
37. **`barman-cloud-check-wal-archive` demands an EMPTY destination, and runs on every archive call until the first WAL lands.** If the object-store path holds a previous incarnation's data, the check fails, archiving never starts, and the state that triggers the check can never clear — a closed loop. `Expected empty archive` means lineage mismatch, not corruption: the fix is a fresh `serverName` or an emptied prefix, then an immediate base backup. `[TALOS-qzbh.4]`
38. **MinIO objects are erasure-coded directories containing `xl.meta`, not files.** `ls` inside the pod shows `drwxr-xr-x` for what is logically one object, `cat` fails, and deleting by filesystem path corrupts the bucket's view. Always mutate through the S3 API (`mc`), scoped to the prefix, and verify sibling prefix count before and after. `[TALOS-qzbh.4]`
39. **`bd search` matches titles only.** Any marker you embed in a description — a signature id, a correlation key — is invisible to it, so an idempotency check built on `bd search` silently reports every already-filed item as new. Use `bd list --all --json` and scan descriptions; `--all` matters, or closed items reappear as fresh work. `[TALOS-qzbh]`
40. **Normalising a log body can destroy the evidence that classifies it.** Rewriting digits to `<n>` to group signatures also turns pino's `{"level":30}` into `{"level":<n>}`, erasing the only proof the line was INFO. Read level facts from the RAW body in SQL, before normalisation. Corollary: a green selftest proves the rules you wrote fire, not that you wrote the right rules — both classifier gaps were found by dry-running against real data. `[TALOS-qzbh]`
41. **`flux reconcile source git` can time out and leave the Kustomization applying the PREVIOUS revision — while reporting success.** An Authentik blueprint then reported `successful` for the old ConfigMap content. Always confirm `lastAppliedRevision` equals the commit you pushed before trusting any downstream status. Related: blueprint discovery can outrun ConfigMap propagation into the pod, so a transient `status: error` or a `psycopg DeadlockDetected` exit is not a bad blueprint — check the end state. `[TALOS-qzbh.3]`

42. **`kubectl delete pod` does not restart a Talos static control-plane pod.** It recreates
    only the _mirror_ object; the kubelet leaves the container running. The pod shows a fresh
    `AGE` while `restartCount` and `state.running.startedAt` are unchanged, and any leader
    `Lease` keeps the **same `holderIdentity` UUID** — a real restart generates a new one. So
    "restart the KCM pod to drop stale in-memory state" silently does nothing. What works:
    `talosctl -n <ip> service kubelet restart`, or deleting the leader Lease (the process exits
    on losing leadership, and if it re-acquires, leadership has still moved to a clean node).
43. **version-checker's `match-regex` and `pin-*` annotations filter AFTER the registry fetch,
    so they cannot reduce load, memory or error volume.** `LatestTagFromImage` reads
    `imageCache.Get(imageURL)` — keyed on the image URL alone — and `Fetch` takes
    `_ *api.Options`, discarding them by design, because the tag cache is shared across every
    pod using that image. The regex is applied in `pkg/version/filters.go`. Their real and only
    job is stopping false "out-of-date" flips.
44. **A Go process in a container needs `GOMEMLIMIT`, and a healthy heap profile does not mean
    healthy RSS.** Goroutine stacks are **not counted in `HeapAlloc`**: version-checker showed
    224 MB heap in use against 511 MB RSS and was OOMKilled at a 512Mi limit. Without
    `GOMEMLIMIT` the GC targets `GOGC` against the _node's_ memory and will walk straight into
    the cgroup ceiling. Set it below the hard limit; raising the limit alone just moves the OOM.
45. **falcosidekick logs an HTTP 500 as `exceeding post rate limit (500)`.** Upstream formats
    `ErrTooManyRequest` in the 500 branch. The number in brackets is the real status; a genuine
    rate limit is 429. Chasing the words instead of the code turned one outage into a fortnight
    of looking for throttling that never happened.
46. **A `/healthz` that does not touch the dependency it needs is not a health check.**
    falcosidekick-ui returned `{"status":"ok"}` without consulting redis and so stayed 1/1
    Running for 24 days while failing every write. The only honest signal was the _sender's_
    view — falcosidekick counting its own deliveries as failed. Alert on the producer, not the
    endpoint that claims to be fine.
47. **A failed run can still exit 0.** `logairr run --clickhouse clickhouse://host:port` dies
    with "too many colons in address" — it wants `host:port`, not a URL — logs the error at
    ERROR level and exits 0 anyway. Grep the output for `level=ERROR` before believing a run
    happened; this one was reported as finished when it had not run at all.

48. **`clusters/catalyst-cluster/` is NOT globbed.** The root kustomization at
    `clusters/catalyst-cluster/flux-system/kustomization.yaml` lists all 78 siblings
    explicitly as `../<name>.yaml`. A Kustomization file dropped in without a line there is
    inert _and silent_ — no error, no event, and `flux get kustomizations` never lists it. It
    looks deployed.
49. **A digest-pinned image means code changes are inert until you rebuild.** Pinning the
    digest is correct — a mutable tag is an upgrade trigger, not a version — but the manifests
    and the binary then version independently. Shipping a route to a port that only exists in
    unbuilt code gives 502 with a correct Service, CNP, endpoint and containerPort. Rebuild
    and repin whenever `internal/` or `cmd/` changes, and always `--platform linux/amd64`:
    every node is amd64, and an arm64 image pulls perfectly then dies with `exec format error`
    _after_ the pull, so it reads as an application fault.
50. **A protocol-relative href is not the same URL to an SPA router.** `//host/` reads as an
    internal path to anything that decides "external" by looking for a scheme, so Grafana's
    `interceptLinkClicks` called `history.pushState` across origins — which throws, after
    `preventDefault()` has already run. Symptom: left-click dead, right-click
    "open in new window" fine. Emit absolute `https://`.
51. **A Secret volume at `defaultMode: 0400` is unreadable by a non-root `runAsUser`.** The
    files are owned by root, so owner-only read locks the process out of its own TLS cert. It
    surfaces as a wall of informer-sync timeouts with the real cause on the _last_ line. Needs
    `fsGroup` plus a group-readable mode, not a wider mode alone.
52. **`go run <tool-import-path>` for a tool that is not a module dependency expands to
    nothing.** `setup-envtest` invoked by bare import path resolved to empty,
    `KUBEBUILDER_ASSETS=""` skipped every envtest spec, and the task still exited 0 — so a
    webhook "proven against a real apiserver" had never run. Declare it in `go.mod` as a
    `tool`, and check a suite reports PASS counts rather than SKIPs before believing it.

53. **A node `Ready` with healthy etcd can still have a dead pod-to-pod datapath.** `cilium-health`
    splits it: `Node: 1/1, Endpoints: 0/1` means host routing fine, overlay dead. Every surfaced
    symptom will name a different layer — Flux, DNS, webhooks. Probe DNS from a pod **pinned to
    each node** (`spec.nodeName`); an unpinned probe lands next to CoreDNS and passes.
54. **Two NICs on one subnet will silently isolate a node's overlay.** Talos DHCPs every link and
    Cilium binds every addressed device, but only one can carry direct routing. Ignore the spare
    **by MAC, never by name** — interface names are not stable across reboots, which is the
    trigger. A cabling change is when this fires.
55. **PDBs make a whole-cluster drain impossible, and eviction is the wrong tool for one.** "Will
    enough replicas remain?" is permanently no when every node is going down, so CNPG primaries
    never evict and die at power-off instead. Use `kubectl drain --disable-eviction` — it still
    sends SIGTERM with the full grace period. And drain **all** nodes before powering **any** off:
    draining does not stop etcd, so only the shutdown order is quorum-sensitive.
56. **Traefik fetches plugin source from GitHub at container start.** A pod that starts before
    WAN works drops every router referencing a plugin middleware — ~174 of them — while `/ping`
    keeps it Ready. Expect this on a cold boot at a new site; the remedy is to bounce the
    DaemonSet once egress is confirmed.
57. **A Kyverno `mutateExisting` policy does nothing without `mutateExistingOnPolicyUpdate: true`.**
    It installs, reports `Ready=True`, and silently never touches an already-admitted resource.
    Always check the mutated object, and for a priority class check the **pod's** `.spec.priority`
    — CNPG does not roll pods for a `priorityClassName` change.
58. **A live object can hold a field git no longer declares, and Flux cannot prune it.** If its
    `managedFields` is empty no manager owns the field, so SSA has nothing to compare. themepark
    kept a deleted ServiceAccount this way and only died when the cold boot recreated its pods.
    Delete and recreate the object; a `0/N` Deployment with `FailedCreate` is the signature.
59. **"Docs are wrong" and "docs drifted" need opposite remedies.** _Episodic_ material (audits,
    retros, finished migration plans) was true on its date and should be archived, not corrected;
    _actively misleading_ docs assert a false present (`helm install traefik`, "FluxCD NOT YET
    DEPLOYED" for ten months) and must be deleted or fixed. Conflating them is how `docs/` reached
    105 files. The remedy for drift is structural — shrink the surface, generate the facts — never
    more diligence. Related: one slug wrapping many deployable units is the real smell, not a
    grouping directory without its own `kustomization.yaml`.
60. **`curl -k` is not evidence for anything a browser will do.** `-k` skips exactly the validation
    a browser enforces, so a `-k` check passes against a cert Chrome refuses — that is how a
    missing SAN survived _every_ live check of `utarr-dist`. The inverse also holds: Homebrew
    `curl` carries its **own** CA bundle and ignores the macOS keychain, so `rc=60 unable to get
    local issuer` is **not** evidence a browser will fail. Pass `--cacert`, judge `ssl_verify=0`.
61. **`*.talos00` can never be made valid by trusting the CA.** A single-label parent makes the
    wildcard invalid on Apple platforms, so each host needs an **exact SAN** (derived hourly by a
    CronJob). A route created between runs is un-installable until it fires — and `-k` hides it.
62. **`defaults write -dict-add` stores booleans as strings.** A Chrome `ExtensionSettings` policy
    written that way yields `override_update_url => "true"`, not `true`; the override silently does
    nothing and Chrome keeps using the manifest URL, with no error anywhere. Use
    `plutil -replace -json` and confirm the type with `plutil -p`.
63. **A readiness probe pointed at manually-published content deadlocks a fresh cluster.**
    `utarr-dist`'s probe read `/updates.xml` from a PVC only a manual `kubectl cp` populates: on a
    rebuild the probe can never pass → Deployment never Available → `wait: true` Kustomization red
    forever → Service with no endpoints → 503. If a probe reads state git does not create, seed it.
64. **A NetworkPolicy timeout proves nothing without an unpoliced control.** `rc=28` from a probe
    pod is indistinguishable from broken DNS or a malformed probe. In the same run, hit a service
    in the same namespace that has **no** policy; only if that returns 200 are the timeouts
    enforcement. That control is also what proved metube is still open east-west (`TALOS-dtfw`).
65. **An nginx server-level `types { ... }` block REPLACES the inherited mime map.** It does not
    extend it, so declaring one type silently serves everything else as `octet-stream`. Set a
    single type per-`location` with `default_type`.
66. **Traefik `basicAuth` needs a single-key Secret.** A two-key Secret makes the router fail to
    register — silently; the route just 404s. And `bcrypt` re-salts on every ESO refresh, so the
    hash churns by design: do not read that churn as drift.
67. **SQLite in WAL mode on NFS dies by SIGBUS.** WAL mmaps the `-shm` file, NFS cannot back that
    mapping, and the fault arrives as SIGBUS killing the process mid-request (tubesync's 502s).
    Any SQLite-backed app needs local-path, not `fatboy-nfs-appdata`.

<!-- /closeout:gotchas -->

---

## How this file is maintained

Run `/closeout-session` at the end of a working session. It appends a new entry and rolls the
oldest out to the archive. Editing by hand is fine; keep the shape.

**Rules that make it stay useful:**

- **Newest session first.** Index keeps the **last 10**; older entries append to
  `docs/session-archive.md` (moved, never deleted).
- **Every entry carries a ticket ledger** — Filed / Closed / Carried. That ledger is the point:
  it answers "what came out of that session" without reading the prose.
- **Distil before you archive.** A session entry ages out, but a lesson it taught should be
  lifted into [Standing gotchas](#standing-gotchas) first. Episodes decay; invariants persist.
- **Record decisions and direction, never live health.** "We chose X because Y" ages well;
  "component Z is currently failing" is wrong within a day and misleads the next person
  debugging. Health belongs in alerts. _(This rule exists because a doc in this repo made
  exactly that mistake and had to be corrected.)_
- **Link to beads, don't duplicate it.** Ticket bodies are the source of truth; this is
  orientation and a pointer.
- **Keep the `<!-- closeout:* -->` anchors.** The command edits between them; the header block
  is deliberately identical across repos so siblings can be scanned side by side.
