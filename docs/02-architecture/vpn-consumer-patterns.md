---
type: architecture
status: current
covers:
  - vpn-gateway
  - protonvpn-cert-manager
freshness: tracks-code
tickets:
  - TALOS-2owu
bluf: >-
  Two topologies — Confined Egress (gluetun in the workload's pod, kernel-enforced
  killswitch) and Shared Exit (standalone gluetun serving a proxy port). They differ in
  leak guarantee and inbound support, but obey one shared invariant: every gluetun
  instance holds its own WireGuard key, because ProtonVPN kills duplicate sessions on a
  shared key.
pinned: >-
  The pattern split does NOT follow the namespace split. Three of four gluetun instances are
  Confined Egress, and two of those live in the vpn-gateway namespace alongside the one
  Shared Exit pod. The naming has implied otherwise and cost debugging time.
claims:
  # The canonical measurement behind "one WireGuard key per gluetun instance" below. It used to
  # be hand-typed in nine places (clusters/catalyst-cluster/protonvpn-cert-manager.yaml,
  # this file, docs/troubleshooting/2026-12-08-qbittorrent-vpn-subsystem.md,
  # infrastructure/base/protonvpn-cert-manager/{consumers/qbittorrent,webhook}.yaml,
  # infrastructure/base/vpn-gateway/{deployment,secure-chrome,securexng}.yaml and
  # applications/arr-stack/base/qbittorrent/deployment.yaml) — one claim now, nine
  # `<!-- docs:gen:metric-port-churn-contention -->` regions. See artifact_metric.go for why a
  # decayed render still shows the value rather than going silent.
  - id: port-churn-contention
    says: a gluetun pod sharing its WireGuard key with a sibling churns its NAT-PMP forwarded
      port at 29.6 changes/hour; the same key held exclusively churns at 2.3/hour (13x)
    mode: verified
    at: "2026-12-08"
    j: 72h of Loki rotation events cross-referenced against gluetun port-change counts,
      bucketed by whether a sibling held the key — see
      docs/troubleshooting/2026-12-08-qbittorrent-vpn-subsystem.md
    f: a comparable contended window measures materially below 29.6/hour, or a free window
      measures materially above 2.3/hour
    value: 29.6 changes/hour contended, 2.3/hour free (13x)
    scope: [path:infrastructure/base/vpn-gateway]
---

# VPN consumer patterns

## TL;DR

- **Two patterns**, chosen per workload: **Confined Egress** (sidecar) and **Shared
  Exit** (proxy gateway).
- **One invariant covers both**: *one WireGuard key per gluetun instance.* ProtonVPN
  identifies a peer solely by its key and kills duplicate sessions.
- Pick **Confined Egress** when a leak is unacceptable or the app needs inbound
  (NAT-PMP). Pick **Shared Exit** when several clients just need a different exit IP and
  can opt in to a proxy.
- The `vpn-gateway` namespace contains **both** patterns. The namespace is not the
  pattern.

---

## The invariant (applies to both patterns)

> **No two live WireGuard sessions may ever share a key.**

ProtonVPN identifies a peer *solely* by its public key and permits one live session per
key, killing duplicates. Two pods on one key therefore steal each other's tunnel
continuously; the loser also loses its NAT-PMP lease, so its forwarded port churns.

Measured on `se-nl-1`:

<!-- docs:gen:metric-port-churn-contention -->

**29.6 changes/hour contended, 2.3/hour free (13x)** — measured verified@2026-12-08, now DECAYED (infrastructure/base/vpn-gateway changed 2026-12-09, verified 2026-12-08): treat this as history, not a current reading. Re-run `72h of Loki rotation events cross-referenced against gluetun po…` and restamp before relying on it.

<!-- /docs:gen:metric-port-churn-contention -->

13×, gated cleanly on contention when the number above is current rather than decayed. The
residual 2.3/h is genuine Proton NAT-PMP flakiness and is not worth chasing.

This is a property of **gluetun instances**, not of workloads, namespaces or patterns. A
Shared Exit pod needs exactly one key no matter how many clients use it; three sidecars
need three keys even if they all exit in the same country.

Full write-up: `docs/troubleshooting/2026-12-08-qbittorrent-vpn-subsystem.md`.

### A key is not a region

A ProtonVPN WireGuard key is **universal across all servers**. The legacy key names
(`se-nl-1`, `se-de-1`, `se-be-1`, `se-in-1`) read like regions and are not — `securexng`
holds `se-in-1` and exits in Germany. That naming is exactly why the fleet looked capped
at four *regions* when it was really capped at four *concurrent sessions*, and why two
rounds of changing exit country never fixed the churn.

Keys are needed per concurrent session. `protonvpn-cert-manager` mints them on demand,
which removes the cap and retires the misleading names. As of the v3 cutover every
consumer holds its own `protonvpn-v3/<consumer>` key.

---

## Pattern A — Confined Egress (sidecar)

gluetun runs **inside the workload's pod**. The app container shares that network
namespace.

```
┌─ Pod ─────────────────────────────────────────┐
│                                               │
│  ┌──────────┐        ┌─────────────────────┐  │
│  │ gluetun  │◄───────┤ app                 │  │
│  │          │  SAME  │ (qbittorrent,       │  │
│  │ owns the │ netns  │  searxng, chrome)   │  │
│  │ netns +  │        └─────────────────────┘  │
│  │ firewall │                                 │
│  └────┬─────┘   the app has NO other route    │
│       │          out. Enforced by the kernel. │
└───────┼───────────────────────────────────────┘
        ▼ WireGuard
    ProtonVPN exit
```

**The killswitch is a kernel property, not a configuration.** There is no second route
out of that namespace, so the app *physically cannot* egress around the tunnel. No
NetworkPolicy is required to make this true, and no app misconfiguration can defeat it.

**Supports inbound.** NAT-PMP port forwarding arrives on the WireGuard interface inside
the namespace, so the app can receive connections. This is the only pattern that does.

**Costs:** one gluetun container per workload, therefore one key per workload. A gluetun
restart interrupts that workload only.

**Current users:** `media/qbittorrent` (needs inbound), `vpn-gateway/secure-chrome`,
`vpn-gateway/securexng`.

### Required settings

- `strategy: Recreate` on the Deployment. A `replicas: 1` Deployment with the default
  RollingUpdate still surges one extra pod (`maxSurge: 25%` → `ceil(0.25) = 1`), so every
  rollout briefly runs two peers on one key. Brief, which is why it went unnoticed for
  months: it presents as a tunnel that takes an oddly long time to settle after a deploy.
- `replicas: 1`, always. Two replicas is the same collision, permanently.
- For inbound workloads the certificate must carry `PortForwarding: true` and Moderate NAT
  **off** (`RandomNAT: true`). These are **per-certificate features**, not server
  properties — a certificate without them never gets a port, whatever server it attaches
  to.

---

## Pattern B — Shared Exit (proxy gateway)

gluetun runs in **its own pod** and exposes a proxy. Clients elsewhere in the cluster opt
in by pointing at that address.

```
┌─ Pod: vpn-gateway/gluetun ──────────┐
│  ┌─────────┐   ┌───────────────┐    │       ┌───────────────┐
│  │ gluetun │◄──┤ socks5-proxy  │◄───┼───────┤ any client    │
│  │         │   │   :1080       │    │ opt-in│ that chooses  │
│  └────┬────┘   └───────────────┘    │       │ to use it     │
│       │        http-proxy :8080     │       └───────────────┘
└───────┼─────────────────────────────┘
        ▼ WireGuard                      a client that forgets to set
    ProtonVPN exit                       the proxy egresses NORMALLY,
                                         over the cluster network.
```

**No killswitch.** A client that is misconfigured, or whose proxy setting some library
ignores, egresses over the ordinary cluster network with no error. The guarantee is "the
client is configured correctly", which is strictly weaker than Pattern A's "there is no
other route".

**No inbound.** Forwarded-port traffic arrives inside the gateway pod's namespace;
routing it onward to a different pod would need DNAT machinery that does not exist here.

**Benefits:** one gluetun and one key serve many clients; adding a client costs nothing.

**Current users:** `vpn-gateway/gluetun` — exposing `socks5:1080`, `http-proxy:8080`,
`health:9999`, `control:8000`.

---

## Choosing

| | Confined Egress | Shared Exit |
|---|---|---|
| Leak guarantee | kernel-enforced, cannot be misconfigured | client must opt in correctly |
| Inbound / NAT-PMP | yes | no |
| Keys needed | one per workload | one per gateway |
| Blast radius of a restart | that workload | every client |
| Cost to add a consumer | a gluetun container + a key | nothing |

**Decision rule:** if a leak would matter, or the app needs inbound, use Confined Egress.
Otherwise Shared Exit is cheaper. When unsure, prefer Confined Egress — the failure mode
of the weaker pattern is silent.

---

## Why the operator does not host the tunnels

A tempting consolidation is to let the operator hold every tunnel and hand out one port
per consumer. It is deliberately **not** built that way:

1. It would convert every consumer to Pattern B, losing the kernel-enforced killswitch for
   workloads that currently have it — including the torrent client, where preventing a
   leak is the entire point.
2. Inbound would need DNAT from the gateway pod to the consumer pod.
3. One pod hosting every tunnel means one restart takes down all VPN connectivity.
4. The operator would need `NET_ADMIN` and would manage WireGuard interfaces and policy
   routing in the same process that holds the account password.

The separation is therefore deliberate:

```
  CONTROL PLANE                           DATA PLANE
  protonvpn-cert-manager                  gluetun
  - SRP auth, cert minting                - carries packets
  - one key per consumer                  - owns the netns (A) or serves a proxy (B)
  - writes Secrets                        - does NAT-PMP
  - drives rotation via the control API
  NO PACKET PASSES THROUGH IT
```

The operator manages **both** patterns; it replaces neither.

---

## Current state

Projected from the VPNConsumer manifests in `infrastructure/base/protonvpn-cert-manager/consumers/`
— MANIFESTS ONLY. `pattern` is a structural fact, not a label this table invents: a sidecar's
`spec.tunnel.workloadRef` names its OWN workload, while the shared-exit gateway's names a
DIFFERENT, dedicated gluetun Deployment it does not own.

<!-- docs:gen:state-vpn-consumers -->

| workload                    | pattern                   | key                          |
| --------------------------- | ------------------------- | ---------------------------- |
| `vpn-gateway/gluetun`       | Shared Exit (proxy)       | `protonvpn-v3/gateway`       |
| `media/qbittorrent`         | Confined Egress (sidecar) | `protonvpn-v3/qbittorrent`   |
| `vpn-gateway/secure-chrome` | Confined Egress (sidecar) | `protonvpn-v3/secure-chrome` |
| `vpn-gateway/securexng`     | Confined Egress (sidecar) | `protonvpn-v3/securexng`     |

<!-- /docs:gen:state-vpn-consumers -->

**`selection` (adopted vs. operator-placed) is deliberately NOT a column here.** It is a fact
the OPERATOR knows from runtime history — whether it placed the tunnel or found one already
running — and git cannot see that: `kubectl get vpnconsumer -A -o wide` (or the key board at
`catalyst-vpn.talos00`) is the only honest source for it. Baking a remembered value into this
table would make it driftable in exactly the way projecting from manifests is meant to prevent.

All four hold distinct keys, all four are off the legacy `protonvpn-credentials` pool, and
nothing references that pool any more. Its ExternalSecrets still sync hourly and its
retirement is TALOS-2owu.7.

**"Adopted" is a third state, and it is not a failure.** The operator manages the key but
did *not* place the tunnel, so it does not know which server gluetun chose and
`spec.server.countries` is **not yet enforced** on that consumer. This is deliberate:
moving a working tunnel merely because the operator has no record of placing it would
cost a 32-89s outage plus its NAT-PMP lease, for every consumer at once on a rollout. The
selection is applied at the first event that justifies that cost — a spec edit, a
`rotation.trigger` bump, or a heal. The key board shows this honestly rather than
reporting a server it cannot verify.

Verified by `infrastructure/base/vpn-gateway/tests/test_vpn_key_exclusivity.py` — offline
guards on the rotator's selection logic, plus a live assertion that no two gluetun pods
reference the same Secret key.

---

## The key board

`https://catalyst-vpn.talos00` — served by the operator itself, read-only, no JavaScript.

It exists because the original collision hid for months purely because **nothing showed
which pod held which key**. Every object was individually correct; the join between them
was wrong.

The centrepiece answers exclusivity **twice**, because the two checks differ in strength
and only the weaker one is currently available:

| check | what it catches | what it misses |
|---|---|---|
| distinct Secret **references** | two consumers wired to one key — the configuration mistake | two *different* Secret keys holding *identical* key material |
| distinct key **fingerprints** | identical material however it is referenced | nothing — but needs a recorded public key |

Today the second reads `0 compared · 4 NOT COMPARABLE`: every key was adopted rather
than minted here, so no public half was ever recorded. **An absent fingerprint is
excluded from the comparison and counted separately**, never silently treated as
distinct — a page reading "4 distinct" having compared nothing would be a green check
that never ran, with better typography.

Cells have four states, and the distinction that earns its keep is **UNKNOWN** (we did
not measure this — hatched, always carries a reason) versus **N/A** (does not apply —
blank, no colour). Three of the four consumers are egress-only and hold no forwarded port
by design; amber there would tell three working consumers they need attention.

The page never writes. These CRs are Flux-managed, so a spec write is drift Flux reverts,
and a UI-set `rotation.trigger` would re-fire on every reconcile.

## Traps

- `/v1/publicip/ip` **returns empty on this cluster.** Never gate logic on it; it silently
  disabled a watchdog entirely and false-failed every rotator Job (TALOS-1gp). Use
  `/v1/vpn/status`.
- `/v1/openvpn/*` legitimately reports `stopped` — the tunnel is WireGuard. Reading it
  produced a wrong diagnosis that a liveness probe was fail-open.
- `SERVER_NAMES` and `SERVER_COUNTRIES` must agree. "country X AND names Y#…" matches no
  server; gluetun retries every 30s, liveness fails and kubelet restart-loops the
  container — 37 restarts on one pod, 2026-09-17.
- gluetun's control API has **no authentication** today and port 8000 is in
  `FIREWALL_INPUT_PORTS`, so anything in the cluster can re-point any tunnel. Worth
  closing once the operator is the only writer.
- A forwarded port that changes every ~50s is **not** Proton being flaky; it is a key
  collision. Check holders first.

## Related

- `docs/troubleshooting/2026-12-08-qbittorrent-vpn-subsystem.md` — the measurement
- `docs/02-architecture/vpn-egress-rotation-designs.md` — the earlier inline-vs-pool comparison
- `infrastructure/base/protonvpn-cert-manager/` — the operator's manifests
- sister repo `panda/protonvpn-cert-manager` — the operator's source

---

## Related Issues

<!-- Beads tracking for this doc -->

- TALOS-2owu — API-driven ProtonVPN credential selection; the operator this doc describes
- TALOS-2owu.7 — retiring the legacy rotator stack, done 2026-12-09
