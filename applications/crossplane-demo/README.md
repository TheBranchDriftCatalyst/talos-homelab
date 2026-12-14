# crossplane-demo

## TL;DR

A **learning + smoke-test** stack (`TALOS-ja5`) that provisions **one minimal CR of every
operator** in the cluster and a tiny Go `flex` service that pokes each backend and reports
OK/FAIL/SKIPPED.

> **Current state: this namespace runs NOTHING.** Under `TALOS-4gg` the demo half was first
> cut down to *Plausible-only*: `demo-flex`, `demo-celery-worker`, the Dragonfly and the
> RabbitMQ cluster all declare **`replicas: 0` in git**, and the Celery
> `ScaledObject` carries `autoscaling.keda.sh/paused-replicas: "0"`. The CRs still exist and
> reconcile — the operators just hold them at zero. Then on **2026-12-04 Plausible itself was
> retired whole** and `plausible/` was deleted, so the one real workload is gone too and the
> per-file "demo paused (Plausible-only)" comments now mean "paused, and nothing else is
> running either". Waking any of it back up is a manifest edit (Flux will revert a
> `kubectl scale`).

## Plausible removal (2026-12-04) — what was destroyed

Deleting `plausible/` removes the `CatalystCNPGAppDB plausible-db` claim and the
`ClickHouseInstallation plausible`. Both store on `local-path`, whose `reclaimPolicy` is
**`Delete`** (asserted by `infrastructure/base/storage/tests/test_nfs_lifecycle_dr.py`), so
their PVCs and the data on them go immediately and are **not recoverable from the cluster**:

- **`plausible_events_db` in ClickHouse — every pageview/event ever recorded** for
  `knowledgedump.space`, `boomtime.knowledgedump.space`, `amber.knowledgedump.space` and
  `amberdark.net`. This had **no backup of any kind**: no barman/CNPG (it is not Postgres),
  and the Velero `weekly-all` schedule runs with `snapshotVolumes: false` +
  `defaultVolumesToFsBackup: false` and the CHI pods carried no opt-in volume annotation, so
  Velero captured the manifests and none of the data. **This loss is permanent.**
- **`plausible_db` in Postgres** — sites, site memberships, the owner user, Stats-API keys,
  TOTP secrets, per-site timezone/dashboard settings. 3 CNPG instances × 2Gi. This one *was*
  backed up: barman-cloud to `s3://cnpg-backups/plausible-db` in MinIO, daily at 03:15.
  Deleting the claim deletes the `ObjectStore` and `ScheduledBackup` CRs, which stops new
  backups and removes the recovery wiring — the **objects already in MinIO are not purged**
  by that deletion, but nothing in git references them any more, so recovering would mean
  re-creating an ObjectStore by hand. Verify/export before considering the bucket prefix
  free to delete.

Also removed with it: the `analytics-sites` registry ConfigMap, the site-reconciler
Job/CronJob, the `plausible-stats-exporter` (and its `plausible-api-keys` ExternalSecret),
the `plausible-secrets` ExternalSecret, all four `plausible*` IngressRoutes, the Authentik
provider/application/LAN-callback for `plausible.talos00`, and the **Analytics Ops** Grafana
dashboard. The 1Password item `plausible` (fields `secret-key-base`, `totp-vault-key`,
`stats-api-key`) is **not** touched by git and must be cleaned up by hand if wanted.

**The actual Crossplane bit is deliberately trivial** — a `provider-kubernetes` `Object` that
renders a ConfigMap (`crossplane-made-this`). It exists to *demonstrate* Crossplane's
reconciliation loop, not to do real work.

> **Don't spread Crossplane into real *in-cluster* workloads from this demo.** See
> [When (not) to reach for Crossplane](#when-not-to-reach-for-crossplane) below — in this
> cluster Flux + ArgoCD already cover everything Crossplane would for native k8s objects. The
> *external, non-k8s* exception has since been taken up for real: AWS lives in
> `infrastructure/base/aws/` (`TALOS-hk7i`), **not** here.

---

## OpenSearch removal (2026-12-14, `TALOS-wkba`) — and how to bring it back

`opensearch.yaml` is **gone from the build**, because a *parked* OpenSearchCluster has no
legal representation in git. The `vopensearchcluster.opensearch.org` validating webhook
rejects the parked state by definition:

```
admission webhook "vopensearchcluster.opensearch.org" denied the request:
at least one node pool must have the cluster_manager role and replicas >= 1
```

So the manifest can say *running* or it can say nothing; it cannot say *parked*. While that
contradiction sat in git, the dry-run of this one object failed **the entire crossplane-demo
Kustomization**, so nothing else in this namespace reconciled either — and a permanently-red
Kustomization is where the next real failure would have gone unnoticed.

The operator kept the symptom alive, too: it relaunched `demo-securityconfig-update` against
a cluster with zero nodes, each attempt waiting 60 × 20 s before failing and being replaced.
Each round left a short-lived `Error` pod, so it was invisible unless you caught it
mid-cycle. There is **no pause knob** on the CRD (`kubectl explain
opensearchcluster.spec.security` offers only `enable` / `enableHotReload` / `enabled`, none
of which gate the securityconfig reconciler), so suspending that loop was never an option —
only removing the cluster, or scaling it back up, which is what being parked rules out.

Nothing consumed it. The "flex util" named in the old file header went with `plausible/` on
2026-12-04; `grep` finds no reference to `demo.crossplane-demo.svc` or `:9200` anywhere else.

**What the prune destroyed** (observed after the merge of #19, not predicted): the
`OpenSearchCluster demo` CR, its `demo-nodes` StatefulSet, and the operator-generated TLS +
`demo-admin-password` Secrets. The securityconfig Job and its pod went with them.

Note which StatefulSet did *not* go. `demo` is **Dragonfly's** — owned by
`Dragonfly/demo` (`dragonflydb.io`), a separately parked component — and correctly survives.
The PR body and an earlier draft of this section both wrongly listed it as collateral; only
`demo-nodes` was ever OpenSearch's. Two components named their StatefulSet after the
namespace's one demo instance, which is how they got conflated.

The 2 Gi PVC `data-demo-nodes-0` **survives**, as expected — the StatefulSet's
`persistentVolumeClaimRetentionPolicy` is `Retain` on both `whenDeleted` and `whenScaled` —
and is left behind as an orphan holding a 129-day-old empty demo index. Delete it by hand if
you want the space back; its PV reclaim policy is `Delete`, so that is one-way.

### ⚠ Re-enabling is destructive on the FIRST successful securityconfig run

Restore the file with `nodePools[0].replicas: 1` (any lower value is rejected) and re-add it
to `kustomization.yaml`. Before you do, understand what the operator will then do — it warns
about this itself, once per attempt, in an event nobody reads:

> *Re-applying securityconfig on an already-initialized cluster; this replaces internal
> users, roles, role mappings, tenants and action groups with the contents of the generated
> securityconfig secret, discarding anything created since via the REST API or Dashboards*

The job targets `-h demo.crossplane-demo.svc.cluster.local` explicitly, so the blast radius
is **this demo cluster only** — no other OpenSearch in the cluster is reachable from it. But
within that cluster, every user, role, role mapping, tenant and action group created outside
the generated `securityconfig` secret is wiped the moment the job can finally connect. If you
ever put something real in this cluster, reconcile it into the securityconfig secret *before*
scaling the nodePool up, not after.

## Quick Reference

```bash
# What's running
kubectl get pods -n crossplane-demo

# The visible Crossplane aspect — desired state (the Object CR) vs the thing it made
kubectl get objects.kubernetes.crossplane.io            # SYNCED / READY
kubectl get providers.pkg.crossplane.io                 # provider-kubernetes INSTALLED/HEALTHY
kubectl get cm crossplane-made-this -n crossplane-demo -o yaml

# See the reconciliation loop with your own eyes
kubectl delete cm crossplane-made-this -n crossplane-demo   # drift it
kubectl annotate object crossplane-made-this poke="$(date +%s)" --overwrite  # force re-observe
kubectl get cm crossplane-made-this -n crossplane-demo      # it's back

# The flex self-test service (no ingress — port-forward or exec).
# NOTE: demo-flex is parked at replicas:0 (see TL;DR), as are the backends it probes.
# These commands need the manifests scaled back up in git first.
kubectl exec -n crossplane-demo deploy/demo-flex -- /flex -once   # JSON report, exit 0 = all ok
kubectl port-forward -n crossplane-demo deploy/demo-flex 8080:8080 &
open http://localhost:8080/status                                 # HTML status table
```

### Web UIs

| URL | Exposure | What |
| --- | --- | --- |
<!-- plausible.talos00 (LAN-only + Authentik) and analytics.knowledgedump.space (public
     /js/ + /api/event tracking) were the two rows here until 2026-12-04. Both routes were
     deleted with the Plausible stack; neither host has a backend any more. The
     external-dns-created Cloudflare record for analytics.knowledgedump.space disappears with
     the IngressRoute annotation that created it. -->
| `demo-flex :8080/status` (Service `demo-flex:80` → pod `:8080`) | Cluster-internal (no ingress) — **currently 0 replicas** | flex OK/FAIL/SKIPPED HTML table |

---

## Deep Dive

### What's in here

| Path | What it provisions |
| --- | --- |
| `registry-pull-secret.yaml` | ESO `dockerconfigjson` for `registry.talos00` (the flex image pull secret) |
| `dragonfly.yaml` | Dragonfly (Redis-compatible) — *paused at `replicas: 0`* |
| `rabbitmq.yaml` | RabbitmqCluster + Queue — *paused at `replicas: 0`* |
| `clickhouse.yaml` | ClickHouseInstallation `demo` (Altinity operator, 1 shard / 1 replica, `local-path`) — *paused via `spec.stop: "yes"`; operator holds the StatefulSet at 0* |
| ~~`opensearch.yaml`~~ | **DELETED 2026-12-14** (`TALOS-wkba`) — was the OpenSearchCluster `demo`. A parked cluster is un-declarable: the admission webhook forbids `replicas: 0`, so the failing dry-run froze this whole Kustomization. See [OpenSearch removal](#opensearch-removal-2026-12-14-talos-wkba--and-how-to-bring-it-back) — re-enabling is **destructive on first success**. |
| `crossplane-provider.yaml` | `provider-kubernetes` v1.2.1 Provider + DeploymentRuntimeConfig + RBAC (pkg.crossplane.io CRDs) |
| `object/` | **The Crossplane demo:** ProviderConfig + `Object` → ConfigMap `crossplane-made-this` |
| `argo-workflow.yaml` | Argo WorkflowTemplate `demo-hello` + SA/RBAC |
| `celery/` | Celery worker + KEDA ScaledObject — *ScaledObject paused at 0* |
| `flex/` | Go service that exercises every backend above, plus the MinIO tenant in ns `minio` (see `flex/README.md`) — *paused at `replicas: 0`* |
| ~~`plausible/`~~ | **DELETED 2026-12-04.** Was Plausible Analytics (`TALOS-4gg`) — CNPG Postgres + Altinity ClickHouse + app, a sites registry + reconciler CronJob, a Stats-API Prometheus exporter, and a CNPG barman-cloud ObjectStore + ScheduledBackup. See the removal note at the top for what data that destroyed. |
| `tests/` | pytest integration suite (dev tooling, **not** part of the Flux build) |

### The Flux split (why `object/` is separate)

`object/` (the ProviderConfig + `Object`) is a **separate Flux Kustomization**
(`clusters/catalyst-cluster/crossplane-demo-object.yaml`) that `dependsOn` this one, gated on a
health check for the `provider-kubernetes` Deployment in `crossplane-system`. The
`kubernetes.crossplane.io` CRDs only exist *after* `provider-kubernetes` installs, so the
`Object` can't be dry-run/applied in the same pass that installs the provider.

The parent `crossplane-demo` Kustomization (`clusters/catalyst-cluster/crossplane-demo.yaml`)
`dependsOn` `operators`, `databases` and `storage`, and runs with **`wait: false`** on purpose —
it only needs to *apply* the CRs; the operators provision asynchronously and the pytest suite
verifies behaviour. (Gating Flux readiness on the `demo-flex` Deployment made a registry hiccup
cascade-block `crossplane-demo-object`.) Both Kustomizations **are** registered in
`clusters/catalyst-cluster/flux-system/kustomization.yaml` and reconcile Ready.

### What the Crossplane demo actually shows

`Object` is a Crossplane **managed resource**: you declare desired state (`forProvider.manifest`
= a ConfigMap) and the provider's control loop drives reality to match — creating it, and
**re-creating it if it drifts**.

**Watch out for the poll interval.** `provider-kubernetes` (default settings) does *not* watch
the managed object; it re-observes on an interval. So after a manual `kubectl delete cm`, the
`Object` will still report `Synced=True` for a while (stale cache) and the ConfigMap stays gone
until the next poll — or until you force it (`kubectl annotate object ... poke=...`). That lag is
a provider config choice, not proof the loop is broken.

### When (NOT) to reach for Crossplane

**Plain Kubernetes does NOT self-heal a deleted ConfigMap** — leaf objects (ConfigMap/Secret/
Service) have no owning controller. So the self-healing you see here is Crossplane, not k8s.
**But Flux would heal it too** if it were a plain manifest in git. The `provider-kubernetes`
case (Crossplane managing a native k8s object) is the *degenerate* one — it buys nothing over
the Flux + ArgoCD this cluster already runs.

Crossplane earns its place only for **external, non-k8s resources** managed as k8s CRs via
GitOps (the Terraform alternative):

| Provider | Manages as a CR | Status in this cluster |
| --- | --- | --- |
| `provider-aws-s3` + `upbound-provider-family-aws` v2.7.0 | S3 buckets (and, via POC-DEMO XRDs, EC2 / ECS Fargate) | **Installed + healthy, in real use** — `infrastructure/base/aws/` |
| provider-cloudflare | DNS records, zones, tunnels | Not installed — external-dns already writes Cloudflare DNS |
| provider-sql | databases/roles *inside* a Postgres/MySQL | Not installed |
| `provider-kubernetes` v1.2.1 | k8s objects (this demo — the pointless case) | Installed; only consumer is this demo |

**Recommendation for this cluster (updated — the escape hatch below has since been taken):**
the original call was "keep this a learning artifact, don't introduce Crossplane into real
workloads," and that still holds for *in-cluster* objects — a purpose-built operator
(external-dns, CNPG, the RabbitMQ/ClickHouse operators here) or Flux does it more simply. But
the *external* case arrived: **`TALOS-hk7i` put real AWS infra on Crossplane.**
`provider-aws-s3` + `upbound-provider-family-aws` v2.7.0 are installed and healthy, and
`infrastructure/base/aws/` holds the XRDs + Compositions:

- `XBucket` — the real one; `offsite-backups` and `models-library` XBucket CRs exist and compose
  (`SYNCED=True`; `READY` was still `False` at the time of this pass)
- `XFargateApp`, `XInstance`, `XGPUInstance` (`TALOS-455u`) — **POC-DEMO, human-gated**

That work lives **there**, not here. This directory stays the `provider-kubernetes`
learning/smoke-test artifact.

---

## Related Issues

<!-- Beads tracking for this doc -->

- `TALOS-ja5` — crossplane-demo: one minimal CR per operator + flex service + Celery/KEDA
- `TALOS-4gg` — Plausible Analytics (CNPG Postgres + Altinity ClickHouse); also the reason the
  demo half is parked at 0 replicas. **Retired 2026-12-04** — the stack is deleted; the only
  surviving artifact is `infrastructure/base/analytics/`, kept because the HyperDX RUM injects
  reuse its body-rewrite plumbing and middleware names
- `TALOS-hk7i` — AWS S3 via Crossplane (`provider-aws-s3` + XBucket) — lives in
  `infrastructure/base/aws/`, referenced above for contrast
- `TALOS-455u` — XGPUInstance POC-DEMO (same, `infrastructure/base/aws/`)
