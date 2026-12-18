# Structure refactor proposal

Planning only · 2026-12-17 · TALOS-xutk

Start with **1** as the first project ownership review, **3** as the clearest standalone code extraction, and **10** as the smallest directory move. Keep those decisions independent. None requires changing a namespace.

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
| 10 | `infrastructure/base/utarr-dist/` | `applications/utarr-dist/` | Move first. Dedicated static extension distribution endpoint. Preserve LAN-only access, update URL and network policy. Check [utarr-dist.yaml](../clusters/catalyst-cluster/utarr-dist.yaml). |
| 11 | `infrastructure/base/infra-control/` | `applications/infra-control/` | Move Headlamp, KubeView and kube-ops-view together as operator-facing UIs. Keep the namespace resource under its current owner and review RBAC. |
| 12 | `infrastructure/base/whoami/` | `applications/whoami/` | Move if used as a demo. Keep here if ingress verification depends on it. Its own deployment and route make it independent of scratch. |
| 13 | `infrastructure/base/databases/dbgate/` and `dbgate-connection-sync/` | `applications/dbgate/` | Defer. Move UI and connection sync together only if independently maintained. Preserve the databases namespace and operator dependencies. Leave the separate teak tenant copy alone. |
| 14 | `infrastructure/base/aws/apps/` | Keep in infrastructure | Contains cloud profiles, identity and provisioning resources. Review hello-whoami as a demo separately. The worker POC and inference nodes are commented out in the parent. Never enable them as a side effect of sorting folders. |

## C. Proofs of concept and ambiguous folders

| # | Current folder | Proposed destination and disposition |
|---|---|---|
| 15 | `applications/scratch/grpc-example/` and `applications/scratch/base/` | Move Go and Python services, Dockerfiles and k8s demo to `../grpc-example/` for local development. Audit scratch Tilt references and carry the wrapper labels. The [scratch root](../applications/scratch/kustomization.yaml) skips [base](../applications/scratch/base/kustomization.yaml). No Argo unless a persistent demo is wanted. |
| 16 | `applications/scratch/vpn-service/` | Archive locally or fold the DDNS script into the maintained VPN project after checking consumers. Excluded from the scratch root. No Argo. |
| 17 | `applications/scratch/scrypted/` | Promote to `applications/home-automation/base/scrypted/` on Flux if permanent. It is the only included scratch child. Preserve its namespace and storage by checking parent transformations before moving. |
| 18 | `applications/scratch/frigate/` | Leave parked in place. The parent documents retained volumes and reactivation requirements. Do not include with Scrypted. |
| 19 | `applications/crossplane-demo/` | Keep paused fixtures on Flux. If development resumes, move `celery/` and `tests/` to `../crossplane-demo/`. Keep provider installation and the dependent `object/` reconciliation separate. An Argo WorkflowTemplate alone does not require Argo CD. |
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

**Keep the four Flux owners.** Change only the path in each corresponding `clusters/catalyst-cluster/<name>.yaml`. Preserve names, resource identities and the existing dependency on `crossplane-demo`. Avoid an aggregate reconciler at `infrastructure/xrd/` that would claim the same resources. Before retiring any demo resources under recommendation 19, identify the shared provider install and migrate its dependents separately.

**Guard against silent test loss.** [pytest.ini](../pytest.ini) currently searches `tests`, `infrastructure/base` and `applications`. Add `infrastructure/xrd` during the first move and compare collected tests before and after. Update hard-coded paths in the onion tests, [nav tasks](../dev/Taskfile.nav.yaml), taxonomy drift test and operational docs. The drift test also reads the operator source and KubeView fixture, so revisit those references during moves 3 and 11. Require identical rendered resources and no planned XRD or Composition deletion before merging each move.

## Migration checks for a future implementation

1. **Establish ownership.** Record the Flux path, nested resources, dependencies, substitutions and live inventory. Check the Argo list for overlap. The suspended [catalyst-llm entry](../clusters/catalyst-cluster/catalyst-llm.yaml) illustrates why a cluster filename alone is insufficient.
2. **For a path move**, render old and new roots with equivalent inputs. Compare resource identities and specs, including generated names, namespaces, selectors, mounts and policies. Update Tilt, CI, tests, docs and relative references. Roll back by reverting both the path and folder together.
3. **For an Argo transfer**, publish the same image and render the project overlay first. Register a manual Application with pruning disabled. Protect objects from Flux pruning before removing them from its inventory. Verify Flux has released them before syncing Argo. Keep shared namespaces, volumes, CRDs and identity configuration with their current owners. See the [Scene Engine cutover notes](../infrastructure/base/argocd/applications/scene-engine.yaml).
4. **Accept or reverse.** Require one reconciler per object, healthy workloads, unchanged routes, successful authentication and intact data. Verify isolation for browser workloads. Restore normal pruning only after comparing inventories. To reverse a transfer, stop Argo sync, release tracking without cascading deletion, restore Flux ownership and verify again.
