# Hybrid LLM archival review

2026-12-18 · TALOS-scrp.2 · [Directory refactor, item 20](structure-refactor-project.md)

**Recommendation** — Archive the entire [15-file prototype](../infrastructure/base/hybrid-llm/) together. There is no workload here to hand to Argo or extract into a new workspace project. The six AWS provisioning steps are the main reason to retain the source. This review leaves the tree in place.

## What the cluster would receive

| Source | Local Kustomize render | Live evidence |
|---|---|---|
| [Root](../infrastructure/base/hybrid-llm/kustomization.yaml) | Three namespaces and one ExternalSecret. The latter reads the shared `onepassword` ClusterSecretStore for `hybrid-llm/aws-credentials`. | `hybrid-llm`, `nebula-system` and `llm-inference` all returned NotFound. |
| [Liqo](../infrastructure/base/hybrid-llm/liqo/kustomization.yaml) | Standalone Namespace, HelmRepository and HelmRelease. The parent excludes this directory. | `liqo-system` returned NotFound. No Liqo CRDs appeared in the cluster list. |
| [Ollama](../infrastructure/base/hybrid-llm/ollama/kustomization.yaml) | Empty standalone render. The parent excludes this directory too. | The [AWS roadmap](../infrastructure/base/aws/ROADMAP.md) describes a separate inference path with a Mac fallback. Leave that path intact. |

No matching live Flux Kustomization path or Argo Application source path appeared in the cluster. A tracked-file search found no deployment root including the prototype and no external invocation of its provisioning scripts in this repository. The [documentation index](INDEX.md) links to the Ollama README.

## Cloud boundary

[provision.sh](../infrastructure/base/hybrid-llm/_scripts/provision.sh) resolves its six scripts relative to its own location. They use AWS CLI credentials and local Nebula certificate material independently of Kubernetes. All seven scripts passed `bash -n`. None was executed.

| Steps | Resources to check with the cloud owner before any future retirement |
|---|---|
| 01 to 03 | Security groups, the EC2 instance tagged `Name=nebula-lighthouse` and its Elastic IP. Check the intended account and region. Scripts default to `us-west-2`. |
| 04 to 05 | The account-specific `ollama-models-` bucket, versions and consumers, plus Nebula entries in Secrets Manager. |
| 06 | The `hybrid-llm-gpu-worker` role, instance profile, attached policies and consumers. |

AWS inventory, external automation and DNS provider state remain unverified. A missing Kubernetes namespace gives no evidence that cloud resources were deleted. No cloud changes are needed for a repository archive. Keep private keys, generated user data and secret values outside the archive.

## Scope of a future move

Move the tracked tree as one unit to a new `infrastructure/archived/hybrid-llm/` directory outside all reconciled roots. Update this review and regenerate the docs index in the same commit. Compare the affected GitOps inventories before and after the move. Expect zero additions or removals. Reverting the move restores the original paths without running provisioning.

The [network checks](../scripts/network-layer-tests.sh) skip the absent Nebula namespace (TALOS-ru9d). The [repository dashboard](../scripts/repo-dashboard.sh) points at a different legacy path. The [former lighthouse DNS declaration](../infrastructure/base/external-dns/dnsendpoints.yaml) survives only in comments. TALOS-jegu.6 tracks the external DNS record separately. Leave Pi-hole's unrelated nebula-sync and the shared secret store untouched.
