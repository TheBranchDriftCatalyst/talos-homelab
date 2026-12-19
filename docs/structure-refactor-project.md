# Structure refactor proposal

Epic TALOS-scrp · Initial inventory TALOS-xutk on 2026-12-17 · Updated 2026-12-18

## Implemented on main

| Beads | Result |
|---|---|
| TALOS-z2ni | Moved Prowlarr, qBittorrent and SABnzbd into `applications/downloads/` and the downloads namespace. Use `group=arr-apps` to find them alongside Sonarr and Radarr in media. See [the namespace split](../applications/arr-stack/README.md). |
| TALOS-xs9x | Moved four Catalyst API packages to `infrastructure/xrd/`, four downloads workloads to `applications/downloads/`, OpenCharts to `applications/trading/opencharts/` and the admin UIs to `applications/infra-control/`. All 82 original Flux roots rendered identically during the path changes. |
| TALOS-ouou | `bootstrap-crds` alone declares DNSEndpoint. ExternalDNS depends on it. The existing CRD UID and DNS record specs survived. |
| TALOS-qbm2 | `namespaces` owns [downloads](../infrastructure/base/namespaces/downloads.yaml). All four consumers depend on it. The Namespace UID and seven PVC bindings survived. |
| TALOS-g6hk | [The provider](../clusters/catalyst-cluster/crossplane-provider-kubernetes.yaml) follows `operators` and gates all four Catalyst XRDs on Healthy and Installed conditions. The demo folder, both Flux entries, legacy Object and ProviderConfig, and namespace were removed. The namespaced API's ClusterProviderConfig remains. |

The three ownership transfers ran with pruning temporarily disabled on the outgoing Flux entries. We restored pruning after checking inventory ownership and object identities. The remaining 81 Flux roots rendered without repeated identities. The dependency graph had no cycles or missing targets. These checks covered the running cluster and local manifests. A fresh cluster was not provisioned.

The demo's Dragonfly, RabbitMQ and ClickHouse volumes were switched to Retain before teardown. All three are Released with their former claim references intact. The RabbitMQ operator could not patch the deleting cluster. After confirming its children were gone, we removed only its remaining deletion finalizer. TALOS-3ud5 tracks the operator permission issue.

## Downloads follow-ups completed on 2026-12-18

All seven enabled indexer connections passed. Prowlarr indexer 6 and the corresponding Sonarr, Chaptarr and Whisparr Eros entries were already disabled (TALOS-cfw7). Legacy Whisparr remains at zero replicas. Its saved qBittorrent credentials were tested through Eros (TALOS-133w).

Separate HTTP and HTTPS routes restored automatic sync for `arr-stack-private` (TALOS-1xyh). The updated offline security checks cover the current Kyverno CEL policies, workloads, dashboard middleware, Boomtime hosts and Zipline route (TALOS-jkft). The selected suites had 85 passes, 13 skips and one deselection.

## Controller ownership and archive review

| Bead | Decision |
|---|---|
| TALOS-scrp.1 | [Argo kasa-exporter](../infrastructure/base/argocd/applications/kasa-exporter.yaml) owns the ExternalSecret `monitoring/kasa-credentials`. ESO maintains the generated Secret. Keep both outside the Flux monitoring inventory. |
| TALOS-scrp.2 | [Hybrid LLM review](hybrid-llm-review.md) recommends archiving all 15 files together. The tree remains in place. Cloud resources and external automation have not been verified. |
| TALOS-scrp.3 | [Bibliohazard](../infrastructure/base/argocd/applications/bibliohazard.yaml) is the canonical BookOrbit fork. Argo follows [the Forgejo overlay](https://forge.knowledgedump.space/panda/bookorbit/src/branch/catalyst/amazon-connectors/deploy/overlays/talos00) in `panda/bookorbit` on `catalyst/amazon-connectors`. |

### BookOrbit deployment boundary

Use [Bibliohazard](https://bibliohazard.talos00) for the fork. The build publishes
`registry.talos00/talos00-registry/bookorbit-next:bibliohazard`. At adoption the
running digest matched `bibliohazard-sha-3c2bc5b`. The overlay uses a moving tag
with an Always pull policy. Replacing a pod can pick up a newer build.
A local `v2` checkout does not identify the deployed version.

Argo manages the fork's Deployment, Service, IngressRoute, data PVC, CNPG Cluster,
Password generator and two ExternalSecrets. The namespace and shared media claims
remain in Flux. The [legacy upstream instance](../applications/media-experimental/base/bookorbit/)
still has separate data and a database under Flux. Do not run the fork's one-time
seed jobs against either live instance during reconciliation.

Scratch remains on hold. Keep the remaining arr-stack at its current path for now. For directory-only moves, compare fresh renders and preserve namespaces. Treat runtime or controller changes as separate migrations.

### Local configuration transfer

TALOS-scrp.4 tracks a separate upload from the local development environment.
The operator identified that environment as authoritative. Neither deployed
instance contains application data that needs to migrate. Preserve local state,
verify compatibility with the deployed fork and keep credentials out of Git.
Shared media claims remain outside this transfer.

## Original recommendations

The paths below describe the original scan. Items 10, 11, 19, 24–27, 30–31, 33 and 36–37 are implemented. Scratch remains on hold. The downloads runtime move extends item 30. The ownership decisions above supersede items 2 and 23. Item 20 has been reviewed only. The other recommendations are proposals.

## How to read the inventory

Paths are relative to talos-homelab. `../name` means a sibling repository at `workspace/name`. Proposed names are suggestions. The scan compared tracked source, image builds, embedded scripts and sibling checkouts with [Flux entry points](../clusters/catalyst-cluster) and the [Argo Application list](../infrastructure/base/argocd/applications/kustomization.yaml). It describes Git intent. Live reconciliation, data retention and image provenance still need verification before any migration.

- **Argo CD** should own workloads released alongside their application code. Put their deployment manifests in the project, preferably under `k8s/talos00/`. Flux continues to install the Application declaration here. [System Graph](../infrastructure/base/argocd/applications/system-graph.yaml) is an example.
- **Flux** keeps shared services and cluster policy under `infrastructure/base/` and packaged workloads under `applications/`. A project can publish an image without taking over cluster deployment.
- **Local only** means a demo or build has no need for continuous reconciliation. A folder with a Dockerfile alone is weak evidence for a new Application.

## A. Projects and possible Argo Applications

| # | Current folder | Proposed destination and owner | Reason and decision needed |
|---|---|---|---|
| 1 | `applications/bt-radar/base/` | `../bt-radar/k8s/talos00/` · one Argo Application | Collector/UI, Wi-Fi and Bluetooth agents share an app database and secrets. Locate the source behind the registry images first. This tree contains manifests. Reuse the source repo if found. Keep the three components together and preserve sensor scheduling. |
| 2 | `applications/media-experimental/base/bookorbit/` | Existing `../bookorbit/k8s/talos00/` · conditional Argo | The sibling has client, server, workers and a build. Flux currently pins upstream `ghcr.io/bookorbit/bookorbit:3.12.0`. Transfer only if the sibling becomes the release source. Keep upstream installs on Flux. Inventory CNPG, OIDC provisioning and shared storage first. |
| 3 | `infrastructure/base/catalyst-nav/operator/` | `../catalyst-nav/` · project build first, Flux deployment initially | Go module, controller code, tests and Dockerfile justify a release pipeline. Keep NavEntry/NavGroup CRDs and taxonomy here. Consider Argo for the controller alone once CRD compatibility and install order are tested. |
| 4 | `infrastructure/base/vpn-gateway/` (browser and search workloads) | `../secure-browsing/k8s/talos00/` · conditional Argo, or `applications/secure-browsing/` on Flux | Group secure-chrome, tor-browser and securexng only if released together. Include their dedicated routes, secret references and policies. Keep gateway service, LAN proxies, CA and shared client rules here. Preserve labels, image transforms and network isolation. The parent omits secure-webtop. |
| 5 | `infrastructure/base/vpn-gateway/image-chrome/` and `image-tor-browser/` | Under project 4 if custom code grows, otherwise existing `../catalyst-images/docker/` · build only | Both contain Dockerfiles. Keep image publication separate from the gateway cutover. No Application per image. |
| 6 | `applications/opencharts/image/` and `applications/godseye/image/` | `../catalyst-images/docker/opencharts/` and `../catalyst-images/docker/godseye/` · builds only | OpenCharts supplies a Dockerfile and nginx packaging. God's Eye uses the upstream Dockerfile. Keep both parent deployments on Flux and update build context paths together. |
| 7 | `infrastructure/base/security/honeypots/haproxy-novelty-bouncer/` | Keep here for now · possible `../honeypot-bouncer/` build | Python logic has a clear boundary but depends on HAProxy. Extract if it needs independent tests and releases. Keep HAProxy, VIP, policies and secrets on Flux. |
| 8 | `infrastructure/base/monitoring/{aws-inventory-exporter,nfs-storage-exporter,tdarr-exporter}/` and `infrastructure/base/external-dns/cf-records-exporter/` | Possible `../homelab-exporters/<name>/` · builds only | Python files and embedded exporter code are candidates for packaging if they share dependencies or CI. Keep scrape configuration, credentials and alerts with the platform. Avoid four new Applications by default. |
| 9 | `infrastructure/base/themepark/server/resources/` | Review `catalyst-nav.js` with project 3 and existing `../catalyst-themepark/` · Flux serves assets | Identify the canonical source before moving generated assets. The server and Traefik middleware use different namespaces. Preserve the nested ConfigMap generator and asset URLs. |

## B. Infrastructure to applications

All destinations in this table retain Flux. Numbers 10–12 have their own cluster entry points. Change the existing spec.path in the same commit as the folder move and retain the Flux object name.

| # | Current folder | Proposed destination | Recommendation |
|---|---|---|---|
| 10 | `infrastructure/base/utarr-dist/` | `applications/downloads/utarr-dist/` | Move directly into its namespace folder under 30. Preserve LAN-only access, update URL and network policy. Check [utarr-dist.yaml](../clusters/catalyst-cluster/utarr-dist.yaml). |
| 11 | `infrastructure/base/infra-control/` | `applications/infra-control/` | Move Headlamp, KubeView and kube-ops-view together as operator-facing UIs. Keep the namespace resource under its current owner and review RBAC. |
| 12 | `infrastructure/base/whoami/` | `applications/whoami/` | Move if used as a demo. Keep here if ingress verification depends on it. Its own deployment and route make it independent of scratch. |
| 13 | `infrastructure/base/databases/dbgate/` and `dbgate-connection-sync/` | `applications/dbgate/` | Defer. Move UI and connection sync together only if independently maintained. Preserve the databases namespace and operator dependencies. Leave the separate teak tenant copy alone. |
| 14 | `infrastructure/base/aws/apps/` | Keep in infrastructure | Contains cloud profiles, identity and provisioning resources. Review hello-whoami as a demo separately. The worker POC and inference nodes are commented out in the parent. Never enable them as a side effect of sorting folders. |

## C. Proofs of concept and ambiguous folders

| # | Current folder | Proposed destination and disposition |
|---|---|---|
| 15 | `applications/scratch/grpc-example/` and `applications/scratch/base/` | Move Go and Python services, Dockerfiles and k8s demo to `../grpc-example/` for local development. Audit scratch Tilt references and carry the wrapper labels. The [scratch root](../applications/scratch/kustomization.yaml) skips [base](../applications/scratch/base/kustomization.yaml). No Argo unless a persistent demo is wanted. |
| 16 | `applications/scratch/vpn-service/` | Archive locally or fold the DDNS script into the maintained VPN project after checking consumers. Excluded from the scratch root. No Argo. |
| 17 | `applications/scratch/scrypted/` | Stay under scratch while deployed there. Moving to `applications/home-automation/base/scrypted/` would require a separate namespace and storage migration because the destination parent sets the namespace. |
| 18 | `applications/scratch/frigate/` | Leave parked in place. The parent documents retained volumes and reactivation requirements. Do not include with Scrypted. |
| 19 | `applications/crossplane-demo/` | **Retire entirely (TALOS-g6hk).** Extract shared components first under 36. Delete all demo-only code, fixtures and manifests. No replacement demo project. |
| 20 | `infrastructure/base/hybrid-llm/` | Investigate for archival. No direct cluster path found. Trace nested references and script consumers before retiring. Keep shared GPU relays and cost controls in `gpu-inference/`. |
| 21 | `applications/homepage/` | Stay on Flux. A sibling `../homepage/` exists, but the instance consumes the upstream gethomepage image. Revisit if the fork ships. |
| 22 | `infrastructure/base/protonvpn-cert-manager/` | Keep Flux deployment and existing `../protonvpn-cert-manager/` code split. This is a useful precedent for project 3. |
| 23 | `infrastructure/base/monitoring/kasa-exporter/` | Compare the remaining ExternalSecret with the existing [Kasa Application](../infrastructure/base/argocd/applications/kasa-exporter.yaml). Verify references before archival. Avoid duplicate secret ownership. |

## D. Shared Crossplane APIs under `infrastructure/xrd/<name>/`

Use a sibling of `infrastructure/base/` for reusable platform APIs with their own lifecycle. Keep an XRD with a service when that service owns the API, composition and release cycle. Use the existing kebab-case directory name so it matches the Flux entry. The scan found **nine XRDs and nine matching Compositions**. Four qualify for the shared directory and five already have an AWS owner.

| # | Current folder or files | Proposed destination | Ownership rationale |
|---|---|---|---|
| 24 | `infrastructure/base/catalyst-onion-app/` | `infrastructure/xrd/catalyst-onion-app/` | Move first. CatalystOnionApp defines a reusable API for onion applications. Carry its provider wiring and contract, rendering, wiring and live tests. |
| 25 | `infrastructure/base/catalyst-websecure-ingress/` | `infrastructure/xrd/catalyst-websecure-ingress/` | Move with its dashboard and taxonomy tests. Keep Traefik and the nav operator in their respective service folders. |
| 26 | `infrastructure/base/catalyst-injected-applet/` | `infrastructure/xrd/catalyst-injected-applet/` | Move with its System Graph example. The API is reusable across applets. Keep the example outside the deployed resource list. |
| 27 | `infrastructure/base/catalyst-cnpg-appdb/` | `infrastructure/xrd/catalyst-cnpg-appdb/` | Move with its backup secret store and dashboard. Zipline, BT Radar and BookOrbit consume this API. Keep the CNPG operator under databases and each database declaration with its application. |
| 28 | `infrastructure/base/aws/` pairs for `xbucket`, `xfargateapp`, `xinstance`, `xgpuinstance`, `xoutpost` | Stay in [the AWS bundle](../infrastructure/base/aws/kustomization.yaml) | AWS owns all five APIs and their provider-specific implementations. If the folder gets crowded, group each pair under `infrastructure/base/aws/xrd/<name>/` without changing its Flux owner. |
| 29 | `infrastructure/base/catalyst-nav/{naventry,navgroup}-crd.yaml` | Stay with Catalyst Nav | These are ordinary Kubernetes CRDs reconciled by the nav operator. Exclude them from the Crossplane catalog. |

**Move the whole API folder.** Each shared package retains `kustomization.yaml`, `xrd.yaml`, `composition.yaml`, `provider-wiring.yaml` and its supporting files. Keep application instances in their consuming Flux or Argo trees. For example, [BT Radar's database](../applications/bt-radar/base/10-appdb.yaml) would follow recommendation 1 while its API definition follows 27.

**Keep the four Flux owners.** For the path changes alone, retain each Flux name and resource identity. Handle the dependency change separately under TALOS-g6hk. Each API must depend on the shared provider after retirement. Avoid a parent reconciler that claims the same resources.

**Guard against silent test loss.** [pytest.ini](../pytest.ini) currently searches `tests`, `infrastructure/base` and `applications`. Add `infrastructure/xrd` during the first move and compare collected tests before and after. Update hard-coded paths in the onion tests, [nav tasks](../dev/Taskfile.nav.yaml), taxonomy drift test and operational docs. The drift test also reads the operator source and KubeView fixture, so revisit those references during moves 3 and 11. Require identical rendered resources and no planned XRD or Composition deletion before merging each move.

## E. Organize applications by destination namespace

Use `applications/<namespace>/<workload>/` for independently deployed workloads sharing a namespace. When the workload and namespace already have the same name, use one folder. Use the namespace rendered on the workload, since the Flux Kustomization itself normally lives in `flux-system`. Preserve existing bases and overlays below each workload.

```text
applications/
├── downloads/
│   ├── metube/
│   ├── tubesync/
│   ├── utarr-dist/
│   └── youtarr/
├── media/
│   └── arr-stack/
│       ├── base/
│       └── overlays/themepark/
├── trading/
│   └── opencharts/
├── home-automation/base/
├── media-experimental/base/
└── zipline/
```

The tree shows selected paths. A namespace folder is for navigation. Each independent Flux entry still points at its own leaf. Do not add a parent Kustomization that also deploys those leaves. Keep shared platform services organized by function and Argo Application declarations organized by project.

| # | Current folders | Proposed destination and decision |
|---|---|---|
| 30 | `applications/metube/`, `applications/tubesync/`, `applications/youtarr/`, `infrastructure/base/utarr-dist/` | Group under `applications/downloads/<existing-name>/`. Preserve all four Flux entries. [Youtarr](../clusters/catalyst-cluster/youtarr.yaml) describes replacing TubeSync, but both are referenced. Confirm retirement separately before moving TubeSync. |
| 31 | `applications/{metube,tubesync}/namespace.yaml` | Establish one `infrastructure/base/namespaces/downloads.yaml` (TALOS-qbm2) in the existing [namespaces reconciliation](../clusters/catalyst-cluster/namespaces.yaml). Preserve labels and make all four consumers depend on it. Handle this separately from 30 using the ownership checks below. |
| 32 | `applications/arr-stack/` | Consider `applications/media/arr-stack/` when another independent media app joins. Keep the Flux path ending in `overlays/themepark/`. Storage and VPN resources targeting media retain their platform owners. |
| 33 | `applications/opencharts/` | Consider `applications/trading/opencharts/` when trading expands. Keep its local Namespace while it is the sole owner. The image packaging decision in 6 is independent. |
| 34 | `applications/home-automation/`, `applications/media-experimental/`, `applications/gaming/` | Keep existing namespace roots and their shared bases. Avoid splitting a base into separately reconciled children merely to standardize depth. Keep singletons such as `zipline/` flat. |
| 35 | `infrastructure/base/databases/dbgate/` and its sync companion | If 13 proceeds, prefer `applications/databases/dbgate/` with connection sync beneath it. Keep shared database operators in infrastructure. |
| 36 | `applications/crossplane-demo/crossplane-provider.yaml` | Move Provider, DeploymentRuntimeConfig, ManagedResourceActivationPolicy and required RBAC to `infrastructure/base/crossplane-provider-kubernetes/` with its own Flux entry after operators. Verify provider readiness before redirecting 24–27 (TALOS-g6hk). |
| 37 | `infrastructure/base/bootstrap-crds/crds/external-dns-dnsendpoint-crd.yaml` and `infrastructure/base/external-dns/dnsendpoint-crd.yaml` | Consolidate under TALOS-ouou. Compare served versions and schemas against existing records before selecting one source. Preserve early bootstrap availability. This is an ordinary CRD outside the XRD catalog. |

### What the local renders revealed

On 2026-12-17, 82 non-suspended paths from the [Flux root](../clusters/catalyst-cluster/flux-system/kustomization.yaml) built locally. Comparing API group, kind, explicit namespace and name across paths found two repeated identities. The scan excludes downstream Helm rendering, Argo sources, generated Crossplane resources and live inventory.

- **Namespace/downloads** appears in both MeTube and TubeSync. Both Flux entries enable pruning. Before dropping either copy, inspect live tracking, protect the Namespace against pruning by both existing owners, verify the protection has reconciled, then transfer ownership and confirm the old inventories release it. The destination's own `prune: false` alone cannot protect against a previous owner. Never delete and recreate the Namespace for this move.
- **CustomResourceDefinition/dnsendpoints.externaldns.k8s.io** appears in bootstrap-crds and external-dns with differences confined to description fields in the parsed specs. Both serve and store v1alpha1. Verify live ownership, Helm behavior and schema compatibility before consolidation. Keep this review independent of the downloads pilot.

For future reviews, compare rendered identities across Flux roots alongside individual builds. Report duplicate owners and allow documented bootstrap exceptions only after reviewing their lifecycle.

## Migration checks for a future implementation

1. **Establish ownership.** Record the Flux path, nested resources, dependencies, substitutions and live inventory. Check the Argo list for overlap. The suspended [catalyst-llm entry](../clusters/catalyst-cluster/catalyst-llm.yaml) illustrates why a cluster filename alone is insufficient.
2. **For a path move**, render old and new roots with equivalent inputs. Compare resource identities and specs, including generated names, namespaces, selectors, mounts and policies. Update Tilt, CI, tests, docs and relative references. Roll back by reverting both the path and folder together.
3. **For an Argo transfer**, publish the same image and render the project overlay first. Register a manual Application with pruning disabled. Protect objects from Flux pruning before removing them from its inventory. Verify Flux has released them before syncing Argo. Keep shared namespaces, volumes, CRDs and identity configuration with their current owners. See the [Scene Engine cutover notes](../infrastructure/base/argocd/applications/scene-engine.yaml).
4. **Accept or reverse.** Require one reconciler per object, healthy workloads, unchanged routes, successful authentication and intact data. Verify isolation for browser workloads. Restore normal pruning only after comparing inventories. To reverse a transfer, stop Argo sync, release tracking without cascading deletion, restore Flux ownership and verify again.
