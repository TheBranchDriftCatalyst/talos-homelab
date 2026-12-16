# CatalystOnionApp — design spec

**Status:** accepted 2026-12-16. Derived from a read-only investigation of the live
cluster; every claim below marked MEASURED was verified against running objects.

## Problem

Publishing a Kubernetes Service as a Tor hidden service currently means hand-writing a
pod with three containers and getting six separate things right, each of which fails
silently. `infrastructure/base/tor-onion-site/` is the only instance and it is a one-off.
Ahmia then needed a second one and reproduced the same traps from scratch, including an
outage caused by one of them.

## Decisions

### D1. The composition never owns the identity PVC

The `.onion` address is derived from `hs_ed25519_secret_key`. It cannot be reissued. Every
other object in the graph — Deployment, two ConfigMaps, NetworkPolicy — is disposable at
roughly 60 s of downtime and a descriptor republish.

Adoption of a hand-written object by `provider-kubernetes` is **unproven anywhere in this
repo** (MEASURED: `managementPolicies: [Observe]` and `toCompositeFieldPath` appear in no
composition; both prior conversions, kubeview and ahmia, were fresh creates), and the
provider defaults to a Delete-capable management policy. Putting the one unrecoverable
object under it buys nothing and risks everything.

Therefore `spec.identity.claimName` is **required with no default** — the consumer declares
the PVC, the composite mounts it. This also dissolves the adoption problem entirely: there
is nothing to adopt.

### D2. The abstraction owns a pod and targets a Service; there is no sidecar mode

A Crossplane composition emits whole objects and cannot inject a container into another
controller's Deployment. Doing it with a Kyverno mutate would mean invisible container
injection into an application's pod.

Ahmia's tor sidecar stays hand-written in its own repo, along with the trade it accepted
(the onion's guard connections are correlatable with crawl traffic — tolerable only because
that service is private and client-authorized).

Consequence: one claim costs one ProtonVPN key, and one key is one live session.

### D3. A tunnel is not optional

MEASURED: from a pod with no VPN, 3 of 4 Tor directory authorities are unreachable while
4 of 4 ordinary hosts succeed. tor then sits at `Bootstrapped 5% (conn)` **with no error
logged**. An onion app without a tunnel is one that silently never publishes, so there is
no `vpn: false`.

### D4. `clientAuth.mode` is required with no default

An empty `authorized_clients/` makes tor publish a descriptor any client can decrypt — the
service becomes public **silently**. The choice must be written down, and `Authorized` with
an empty client list must be rejected at admission rather than merely discouraged.

### D5. No key generation in-cluster, ever

MEASURED on running containers: `osminogin/tor-simple`, `alpine:3.21` and `alpine/k8s`
all report `openssl` NO and `base32` NO. An earlier ahmia revision generated the client
keypair in an initContainer and CrashLooped the site for twenty minutes on
`openssl: not found`. Client keypairs are generated on the operator machine; only public
halves ship.

### D6. v1alpha1 declares no status fields

Publishing `status.onionAddress` requires an Observe-only Object plus a
`toCompositeFieldPath` patch, neither of which has precedent here. `status.url` on the
sibling XRD is the cautionary case: declared, never populated. Do not declare a field
without proving it can be filled.

## API

```yaml
apiVersion: net.catalyst.io/v1alpha1
kind: CatalystOnionApp
spec:
  backend:   {service, port, selector}      # Service only, same namespace
  identity:  {claimName, subPath}           # claimName REQUIRED, no default
  vpn:       {secretRef: {name, key}, controlPort}
  clientAuth:{mode: Public|Authorized, clients: [{name, publicKey}]}
```

### Deliberately absent

| Field | Reason |
|---|---|
| `onionAddress` | Derived from the key. A spec field lets a claim assert an address the key cannot produce. |
| `regenerate` / `rotate` | One keystroke to irreversibly lose the address. No safe value exists. |
| `storageClassName`, size, `accessModes` | The composition owns no PVC; also immutable once bound. |
| a `VPNConsumer` block | Operator-owned CR. A namespaced claim minting one lets an app allocate a key and silently steal another workload's tunnel. |
| the `protonvpn-gluetun` ConfigMap | The operator's Role is `get, update` with no `create`. Flux declares the shell. |
| operator `Role`/`RoleBinding` | A namespaced claim minting RBAC for a cluster-scoped operator is privilege escalation. |
| `vpn: false` | See D3. |
| `runAsUser`, `fsGroup`, capabilities | Properties of the image. `runAsNonRoot` with no numeric uid is refused outright for an image that names its user. |
| `HiddenServiceVersion`, `SocksPort` | v3 only; `SocksPort 0` always, so the daemon can never become a proxy. |

## Emitted objects

1. `ConfigMap` torrc — `SocksPort 0`, `DataDirectory` a **subdirectory** of the mount
   (the NFS root is root-owned; `fsGroup` grants access without ownership, so tor refuses
   with "not owned by this user"), `HiddenServicePort 80 <service>:<port>`.
2. `ConfigMap` authorized clients — emitted in **both** modes, empty under `Public`, so the
   directory's state is explicit in git rather than being the absence of a file.
3. `Deployment` — `strategy: Recreate`, init `gluetun-catalog` (**name is load-bearing**:
   the operator reads its termination message as the catalog digest) and `prepare-onion-dir`.
4. `NetworkPolicy` — plain `networking.k8s.io/v1`, **not** Cilium (endpointSelectors have
   matched nothing against dotted labels here, and a policy that selects nothing is
   indistinguishable from one that works). Closes the gluetun control API, which served the
   WireGuard private key to any pod.

### Must not emit

`Namespace` (an ArgoCD prune deletes it and cascades), the identity PVC (D1), `VPNConsumer`,
the catalog ConfigMap, operator RBAC, any `Secret`, any `Job` (a Job spec is immutable, so a
composed Job wedges permanently on the first spec change — ahmia's export Job works only
because it is an ArgoCD hook with `BeforeHookCreation`, which Crossplane has no equivalent of).

## Derived, not configured

`DNS_KEEP_NAMESERVER=on` is set when the backend is a Service. gluetun rewrites
`resolv.conf` to 1.1.1.1 otherwise and no `*.svc` name resolves at all.

`backup.velero.io/backup-volumes` is stamped non-optionally. MEASURED: `velero-weekly-full`
runs `includedNamespaces: ['*']` with `defaultVolumesToFsBackup: false`, which is exactly
the annotation-opt-in path, and node-agent runs on all 5 nodes — so the annotation alone
buys weekly backup with no schedule edit. An onion app the platform creates is one the
platform backs up.

## Out of scope

The `tor-onion-site` migration (separate plan). Content authoring. Status fields (D6).
