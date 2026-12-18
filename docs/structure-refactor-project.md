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

## Migration checks for a future implementation

1. **Establish ownership.** Record the Flux path, nested resources, dependencies, substitutions and live inventory. Check the Argo list for overlap. The suspended [catalyst-llm entry](../clusters/catalyst-cluster/catalyst-llm.yaml) illustrates why a cluster filename alone is insufficient.
2. **For a path move**, render old and new roots with equivalent inputs. Compare resource identities and specs, including generated names, namespaces, selectors, mounts and policies. Update Tilt, CI, tests, docs and relative references. Roll back by reverting both the path and folder together.
3. **For an Argo transfer**, publish the same image and render the project overlay first. Register a manual Application with pruning disabled. Protect objects from Flux pruning before removing them from its inventory. Verify Flux has released them before syncing Argo. Keep shared namespaces, volumes, CRDs and identity configuration with their current owners. See the [Scene Engine cutover notes](../infrastructure/base/argocd/applications/scene-engine.yaml).
4. **Accept or reverse.** Require one reconciler per object, healthy workloads, unchanged routes, successful authentication and intact data. Verify isolation for browser workloads. Restore normal pruning only after comparing inventories. To reverse a transfer, stop Argo sync, release tracking without cascading deletion, restore Flux ownership and verify again.
