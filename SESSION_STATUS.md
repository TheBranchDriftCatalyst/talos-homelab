# Session Status — talos-homelab

<!-- closeout:header -->

**Kind:** Talos Kubernetes homelab · infra + GitOps · **Tracker:** beads (`bd`) · **Updated:** 2027-01-01
**Pick up here:** `TALOS-hzgs` (P0 — the dead-man's switch is unarmed: the `alertmanager-heartbeat` Secret does not exist, verified NotFound, so the watchdog posts to `heartbeat.invalid` and a dead alerting pipeline is indistinguishable from a healthy one. One Secret, and it gates trusting every other alert) · **Deadline item:** none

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

The previous Now (`TALOS-fxo2.4`, the MinIO image) is **closed**, as are `TALOS-a8vo.4`,
`TALOS-fxo2.1` and `TALOS-6j4p`. What replaces them is not a single ticket but a cluster of P0s
that all say the same thing from different angles.

| | |
|---|---|
| **Now — `TALOS-hzgs`** | The dead-man's switch is unarmed. `alertmanager-heartbeat` is **NotFound** (verified, not inferred), so `PipelineHeartbeat` posts to `heartbeat.invalid`: if the whole alerting pipeline dies you get silence, which reads exactly like health. One Secret. It also unblocks `TALOS-mbgk` (the Talos join secrets are public in GitHub history). |
| **Then — `TALOS-e6r4`** | The samson master key is one 32-byte file on one disk. `pkg/escrow` + `samsonctl custody export-master` are built and verified end-to-end, and **the backup has still not been taken**. A verified tool and a taken backup are different things; only the second survives a dead disk. Blocked by `TALOS-t9ng` (`samsonctl` is not in the samsond image — two-line Dockerfile change). |
| **The backup cluster — one problem, four tickets** | `TALOS-noc2` (122 of 123 local-NVMe volumes are hostPath and structurally invisible to Velero — plex, jellyfin, zot, neo4j, forgejo, dungeon-library Postgres have never been backed up), `TALOS-yu9h` (schedules capture ~20 of ~230 PVCs; the rest is manifests only), `TALOS-3nza` (everything that _is_ captured lands on one single-drive MinIO on the production NAS, no object-lock, no off-site). Read together; this is a project, not a ticket, and deserves a fresh session. |
| **Explicitly not next — `TALOS-suxd.11`** | Moving log collection to `otelcol.receiver.filelog` is the right next step on the observability epic and should **not** be picked up casually: five interlocking requirements, acceptance is per-container row-count parity across a dual-run cutover, and Alloy rejects its ENTIRE config on one error — taking logs, metrics and traces down together. It is also gated on `.7` (the MinIO `loki` bucket). Give it a dedicated run. |
| **Now — `TALOS-e6r4`** | The samson master key is one 32-byte file on one disk. `pkg/escrow` + `samsonctl custody export-master` are built and verified end-to-end, and **the backup has still not been taken**. A verified tool and a taken backup are different things; only the second survives a dead disk. |
| **Blocks it — `TALOS-t9ng`** | `samsonctl` is not in the samsond image (verified by exec, not assumed), so `export-master` cannot run inside the pod. Two-line Dockerfile change. |
| **Same root, read together** | `TALOS-noc2` (122 of 123 local-NVMe volumes are hostPath and structurally invisible to Velero), `TALOS-yu9h`, `TALOS-3nza` (every backup path lands on one Synology), `TALOS-hzgs`. The samson keystore inherits all of these. |
| **Next — `TALOS-w83j`** | `authority.threshold = 1`, so the CSI node key also satisfies `ShredKey`; only the passphrase separates a machine from an operator. `config.Signer.role` already exists and is unused. Do **not** raise the threshold before the role split — it would lock the CSI driver out of every volume. |
| **Then — `TALOS-0vyr`** | The `SamsonVolume` CRD and operator. The StorageClass half already works, so this is policy and inventory, not plumbing. |
| **Explicitly not next — HA for the custodian** | Three replicas would be _broken_, not merely unhelpful: the approval cache is a per-process map, so approve lands on one pod and unseal on another. Real HA is k-of-3 Shamir across independent hosts — and **not** a k3s cluster, which re-creates the very problem the Pi move exists to fix. Recorded on `TALOS-196x`. |
| **[Directory refactor](docs/structure-refactor-project.md) · TALOS-scrp** | Argo owns the canonical Bibliohazard fork and Kasa credentials declaration. TALOS-scrp.4 tracks the separate upload of authoritative local dev configuration. TALOS-scrp.8 retired legacy BookOrbit. Keep the bookorbit OIDC client for Bibliohazard. [Hybrid LLM review](docs/hybrid-llm-review.md) complete, archival deferred. Downloads and follow-ups complete. Scratch stays on hold. |

<!-- closeout:sessions -->

### 2026-12-24/2027-01-01 — Loki and Tempo retired; ClickStack is the only log store now

**Commits:** 85 · **Scope:** `infrastructure/base/{monitoring,security,argocd,minio,backup,kube-system,storage}`, `applications/home-automation/`, `tests/telemetry/`

**Filed:** `TALOS-hqnn`, `TALOS-nuou`
**Closed:** `TALOS-68l6`, `TALOS-p75j`, `TALOS-suxd.{1,2,3,4,5,6,10}`
**Carried:** `TALOS-suxd.7` (only the 6.2G MinIO `loki` bucket remains, and it gates `.11`→`.12`), `TALOS-suxd.8` (Part A shipped, Part B — Grafana→HyperDX deep links — not started), `TALOS-nuou` (2,476 facet keys, 75% from one container name)

**Loki and Tempo are gone.** The teardown gate was measured from Loki's own `/metrics` over the
network — its container is distroless, so there is no shell to exec — and
`loki_distributor_lines_received_total` was flat to six significant figures across 45s before the
cut. `.8` Part A then landed native k8s metrics in the ClickStack collector: the OpAMP merge
semantics were probed in two steps rather than assumed, which was worth it, because step 1 proved
a locally-declared receiver is **defined but never wired** — the pipeline key belongs to OpAMP
until you declare it as a strict superset. `/kubernetes` went from zero metrics to the full set.

Six apps now carry operator-injected OTel SDKs and **Node auto-instrumentation works here for the
first time**. Browser RUM was scoped to public `knowledgedump.space` only — which removed
essentially all of it, since 15,821 of 15,821 sessions in 24h were Grafana. ahmia/onion-goblin and
tor-browser were torn down at the operator's request; manifests kept, data destroyed.

**Found, not built — and the costly one was self-inflicted.** Enabling
`k8s.pod.cpu.utilization` **hard-fails the collector** behind a default-on feature gate, and
**log ingest sat at zero for ~12 minutes while `kubectl` showed `1/1 Running`, 0 restarts** — the
OpAMP supervisor survives the collector binary exiting. It was found only because the nine
expected metrics had not arrived; a pod-status check would have reported success on a dead
pipeline. Separately: the operator's own default `autoinstrumentation-nodejs:0.52.0` **does not
exist upstream** (HTTP 404, not a credential problem — the Python image pulls from the same
registry); the Python SDK's Django instrumentor binds _empty_ settings at interpreter start, so
`DJANGO_SETTINGS_MODULE` is necessary but **not sufficient**; and the SDK **replaces**
`PYTHONPATH` rather than appending. Two apps went down briefly on those.

**Two things that looked broken and were not.** The 16 "broken" dashboard panels the `--live`
audit reported were a **macro-substitution bug in the test harness**, proven by sending the same
SQL to the real datasource and getting 3,593 rows — one step from "fixing" 16 working panels.
HyperDX's dead Infrastructure tab was `metric_log`/`asynchronous_metric_log` deliberately removed
since Dec 13; re-enabled with a 1-day TTL after establishing the recursion that config guards
against is a **stdout** loop these tables never touch. Also retracted honestly:
`OTEL_PYTHON_LOG_CORRELATION` alone does **not** fix log↔trace correlation — it does not change
the formatter, so nothing reaches stdout. Cost: ~$700.

### 2026-12-21/23 — Encrypted PVCs: key custody, a CSI driver, and a master key with no backup

**Commits:** 23 (19 `workspace/samson-option`, 4 here) · **Scope:** `workspace/samson-option` (relocated + published), `infrastructure/base/{samson,namespaces,argocd}`, `clusters/catalyst-cluster`

**Filed:** `TALOS-laz8` (epic), `TALOS-886b`, `TALOS-9h40`, `TALOS-tho9`, `TALOS-uf4k`, `TALOS-0vyr`, `TALOS-kwv5`, `TALOS-196x`, `TALOS-qnr0`, `TALOS-pbzi`, `TALOS-w83j`, `TALOS-btmf`, `TALOS-pnxh`, `TALOS-e6r4`, `TALOS-t9ng`, `TALOS-irhl`, `TALOS-sgfw`
**Closed:** `TALOS-886b`, `TALOS-9h40`, `TALOS-tho9`, `TALOS-qnr0`, `TALOS-uf4k`
**Carried:** `TALOS-e6r4` (P0 — the master key still has no taken backup), `TALOS-t9ng` (take it; blocked on samsonctl not being in the image), `TALOS-0vyr` (the CRD), `TALOS-w83j` (threshold is 1, so the node key also satisfies ShredKey)

**Landed.** PVCs on `samson-encrypted` now get a LUKS2 container whose key lives with an
off-cluster-by-design custodian. A pod blocks at `MountVolume.MountDevice` with
`FailedPrecondition … is SEALED … approve it with samsonctl custody approve`, mounts once
approved, and re-seals on custodian restart — the rebind gate enforced by the kubelet, verified
on hardware, not in a harness. `pkg/escrow` seals the master key under the operator passphrase
for offline/1Password storage, every sink read back and compared before anything reports success.
The custodian deliberately stays **single-replica**: the approval cache is a per-process map, so
three replicas would refuse ~⅔ of unseals — the Authentik outpost bug in a new costume.

**Found rather than built, and these were the valuable part.** `proto/samsonpb/` was gitignored
by a _directory_ rule, so `samson.proto` — the source of the entire gRPC API — had **never been
committed**. No clone of that repo could build, which is the real reason every image in its
history was hand-built on a workstation. Separately: the master key sat on one node's local disk
with `reclaimPolicy: Delete` and no verified backup, which made encryption a **net negative** —
without samson a dead disk loses one node's data; with samson in front, the same disk loses every
encrypted volume cluster-wide.

**Costs, plainly.** Five deploy-time faults each of which built clean: a `go mod tidy` that
bumped the toolchain past every Dockerfile, a guessed `csi-provisioner` version that did not
exist, a missing `fsGroup` that made a 0400 key unreadable, an unbounded LUKS PBKDF that
OOM-killed the node plugin mid-format (surfacing only as "connection refused"), and — the
humbling one — **standing gotcha #3 in this very file**, a kustomization `namespace:` silently
rewriting the CSI objects' namespace. Knowing a gotcha is written down did not stop me walking
into it. Three of my own cryptdev guards collapsed "definitely blank" with "could not read",
which would have _formatted_ a device we merely lacked permission to probe. Four mutation probes
scored as "caught" when they had only failed to compile, and three verifications passed
vacuously — including a ciphertext check whose control also found nothing, and a CI watcher that
reported TIMEOUT because its credential file had been wiped by a session-directory rotation.

---

### 2026-12-17 — Ahmia became ONION GOBLIN: a 1:1 React port, a rename, and four backups that were not backups

**Commits:** 32 (28 `workspace/ahmia`, 4 here) · **Scope:** `workspace/ahmia/{site,web,k8s,images}`, `infrastructure/base/{authentik,aws,protonvpn-cert-manager,talos00-san-discovery}`

**Filed:** `TALOS-n3xc`, `TALOS-3267`, `TALOS-6sj7`, `TALOS-jsml`, `TALOS-4q86`, `TALOS-e11e`, `TALOS-juoj`
**Closed:** `TALOS-juoj`, `TALOS-e11e` (declined — the deployment is not public, so no abuse address is owed; two reopen triggers recorded on the ticket)
**Carried:** `TALOS-3267` (fourteen scattered safety mechanisms, and the one they key off is inert), `TALOS-6sj7`, `TALOS-jsml`, `TALOS-4q86`

**Landed.** The Ahmia fork's UI is now compiled from React at **build time** into real Django
templates — `{{ }}` and `{% %}` survive because React's escaper only touches `& < > " '`. No Node
at runtime, no SSR, no second container: the decision rested on a measurement, that the site was
_already_ zero-functional-JavaScript (its only two `<script>` tags were jQuery nothing called and a
block `core.html` never rendered). Fifteen templates, a `cmp` guard that fails the build on drift in
either direction, and `core.html`/`styles.css` deleted. The product renamed to ONION GOBLIN across
copy, 23 k8s objects, Authentik and the hostname (`goblin.talos00`); the Django package became
`onion_goblin`. Four names were kept deliberately — three PVCs and the ES StatefulSet, because a
StatefulSet derives its PVC name from its own name and that volume holds ~40k documents with no
backup.

**Found, not built — this is the half worth reading.** The Dockerfile's `absent()` helper passed on
a **missing file**: `grep` on a nonexistent path exits 2, so `if grep …; then fail; fi` takes the
false branch. Deleting jQuery would have turned two supply-chain guards into green checks that
checked nothing. The onion-identity `PushSecret` had **never once synced** — 1Password Connect's
token is read-only — while pinning the app to `Degraded` with every child resource `Healthy`.
Retargeting it to SSM then reported `Ready=True` and destroyed the key in transit: an SSM value is a
UTF-8 string, 26 of the 96 bytes were replaced with `U+FFFD`, and the ASCII header survived so the
corrupted copy still _looked_ like a tor key. Caught only by restoring and comparing hashes. The
homepage was advertising **upstream's `.onion` address** under this site's name.

**What it cost.** I misread an incomplete journal as a dead workflow and launched a **second**
workflow doing the same five steps concurrently in one repo; the `cmp` guard is the only reason it
cost nothing. I renamed the _registry repository paths_ during the k8s sweep and pushed it —
`ImagePullBackOff` on every pod, because a registry path is not a Kubernetes object name. Four
separate edits failed on indentation I had read through my own output formatting before I switched
to line indices. And I declared the hostname cutover done on `curl -sk`, which skips exactly the
TLS validation that was failing: in Chrome the site was an error page, because `*.talos00` is a
single-label parent that Apple rejects outright and the new host had no explicit SAN. The browser
check the operator asked for is what found it; SAN discovery now runs every 15 minutes instead of
hourly.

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

68. **`grep` on a nonexistent path exits 2, so an `if grep …; then fail; fi` guard PASSES.**
    Any guard that names a file must assert the file exists first, or deleting that file converts
    the guard into a green check that reads nothing. The same shape bit a `@-moz-document` check on
    collected CSS in the same session.
69. **An SSM Parameter Store value is a UTF-8 string — raw binary is silently destroyed.** A
    96-byte tor key round-tripped as 148 bytes with 26 bytes replaced by `U+FFFD`, while
    `PushSecret` reported `Ready=True reason=Synced` and the Application reported `Healthy`. Base64
    before pushing, and prove a backup by **restoring** it: compare a truncated sha256 _and_ the
    byte length.
70. **`*.talos00` is a single-label parent, so Apple platforms reject the wildcard entirely.** Every
    `*.talos00` host needs its own explicit SAN; a new host is unreachable in a browser until SAN
    discovery runs. `curl -k` cannot see this — it skips the validation that fails.
71. **Renaming a Kubernetes object is not renaming a registry repository path.** `image:` lines are
    a different namespace; sweeping them points at repositories that do not exist.
72. **A StatefulSet derives its PVC name from its own name**, so renaming the set orphans the
    volume. ArgoCD's `resources-finalizer` likewise cascades to PVCs when an Application is deleted
    — renaming an app by delete-and-recreate destroys its data.
73. **Authentik blueprint `identifiers:` are the primary key.** Changing one does not rename the
    object; the next apply fails to match and creates a _second_ provider while the outpost union
    still points at the first. Discovery also reads the mounted file, which can lag the ConfigMap by
    seconds — check the mount timestamp, and read the record back rather than the exit code.

74. **`cryptsetup luksFormat` sizes argon2id to available RAM (up to 1 GiB) and OOM-kills a
    normal container mid-format.** The kill surfaces as an unrelated "connection refused" and is
    visible only in the pod's `lastState`. Worse, the header is written before the kill, leaving
    a valid LUKS container with no usable keyslot — unopenable _and_ unformattable, because that
    is indistinguishable from a real volume whose key was lost. Bound `--pbkdf-memory` and assert
    it in a test.
75. **A gitignore _directory_ rule swallows hand-written source living beside generated code.**
    `proto/samsonpb/` ignored the `.proto` itself, so the repo could not be built from a clone and
    every image was hand-built. If a build works only on the machine that wrote the files, check
    what is tracked before believing the pipeline.
76. **A mutation that fails to compile is not a caught mutation, and an exit code after a pipe
    belongs to the last command.** Four probes scored as "caught" on build errors; several
    `$?` readings reported the status of `head`. A mutate/verify harness must reject a non-zero
    exit with zero _test_ failures, and a containment check needs a control that demonstrably
    finds what it is looking for before its absence means anything.

77. **A pod can be `Ready` with 0 restarts while its main binary is dead.** The ClickStack
    OpAMP supervisor keeps running when the collector exits, so `kubectl get pods` showed `1/1
    Running` through ~12 minutes of **zero** log ingest. After any collector config change,
    verify by ROW COUNT in `otel_logs`, never by pod readiness. Same shape as the Traefik
    bouncer in #5: the process that stays up is not the process doing the work.
78. **Deleting an in-cluster ArgoCD `Application` that Flux declares is not a teardown.**
    kustomize-controller re-applies it within minutes and ArgoCD rebuilds the whole stack from
    its source repo. The resource has two owners and the OUTER one wins — remove it from this
    repo, not from the cluster. Related: an ArgoCD sync stuck `Running` on a pre-fix revision
    blocks both `selfHeal` and the cascade finalizer; `argocd app terminate-op <app>` is the
    unblock, and it was needed three times in one session.
79. **`lan-only` includes `10.0.0.0/8`, which is the pod AND service CIDR.** Every pod in the
    cluster satisfies it, so "it's already lan-only" is not an answer to "can the cluster reach
    it". `lan-only-strict` (192.168.0.0/16 + loopback) is the one that excludes in-cluster
    callers. Adding a second `lan-only` route is a no-op that looks like a fix.
80. **A green run can be served by a fallback path you did not intend.** The GPU S3→EBS cache
    "worked" only because the instance role lacked S3 read and the job silently fell through to
    an HF-direct download. Verify WHICH path served the success, not that it succeeded.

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
