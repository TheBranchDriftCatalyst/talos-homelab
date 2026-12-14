# qBittorrent VPN subsystem — forwarded-port churn, diagnosed end to end

**Date:** 2026-12-08
**Scope:** `media/qbittorrent` (gluetun + port-sync + qBittorrent), and its dependency on the shared ProtonVPN WireGuard keys in `infrastructure/base/vpn-gateway/`.
**Mode:** read-only investigation. Nothing on the cluster was changed; no manifests edited. This file is the only artifact written.

---

## The one-paragraph answer

The forwarded-port churn is **not** ProtonVPN architecture and **not** one bad server — the committed root-cause comment in `deployment.yaml` (lines 267-297) is **wrong**. The churn is **self-inflicted key sharing**. qBittorrent's gluetun is pinned to the WireGuard key `se-nl-1`, but that is one of only **four** keys in the 1Password item `protonvpn-wireguard`, and the `vpn-rotator` CronJob shuffles the two `vpn-gateway` pods (`gluetun`, `securexng`) across those **same four keys every 35 minutes**. Roughly half the time one of them lands on `se-nl-1`, at which point two live WireGuard peers present the **same public key** to ProtonVPN. WireGuard identifies a peer solely by its key, so Proton's peer table is overwritten by whichever side last handshook, and qBittorrent's tunnel endpoint is repeatedly stolen. Each NAT-PMP renewal (every 45 s) then lands on a backend gateway that has no record of the lease and issues a fresh port → `external port changed`. The correlation is decisive: **29.6 port changes/hour while a sibling holds `se-nl-1`, versus 2.3/hour when it is free** — a 13× difference gated cleanly on contention, with the WireGuard endpoint-steal as the physical mechanism. gluetun is renewing **correctly** (it re-requests the port it holds, not port 0), so no gluetun version fixes the churn; a newer image only helps two smaller, separate failure modes. The fix keeps ProtonVPN: give qBittorrent a **dedicated WireGuard key** that nothing else uses and the rotator never touches.

---

## Root cause, with evidence

### What the churn looks like right now

Live gluetun log (pod `qbittorrent-77d97d588-lcpj9`, started 01:52:04Z):

```
02:02:11Z ERROR [port forwarding] external port changed: 47255 changed to 61247
02:02:12Z INFO  [port forwarding] gateway external IPv4 address is 212.92.104.235
02:02:57Z ERROR [port forwarding] external port changed: 61247 changed to 58887
02:02:57Z INFO  [port forwarding] gateway external IPv4 address is 212.92.104.230
02:03:58Z ERROR [port forwarding] external port changed: 58887 changed to 52836
...
```

`kubectl logs -n media deploy/qbittorrent -c gluetun | grep -c "external port changed"` = 15 in the first ~40 min of this pod's life, each one ~60 s apart during the contended window.

### gluetun is RENEWING, not re-requesting — the owner's highest-value hypothesis is refuted

Source, `internal/provider/protonvpn/portforward.go` at the **pinned v3.41.3** (commit `3d1e20c`), function `KeepPortForward`:

```go
const refreshTimeout = 45 * time.Second     // line 86
...
const internalPort = 0                       // line 98
const lifetime = 60 * time.Second
_, _, assignedExternalPort, _, err := client.AddPortMapping(ctx, objects.Gateway,
        networkProtocol, internalPort, p.portForwarded, lifetime)   // line 103
...
if p.portForwarded != assignedExternalPort {                        // line 114
        return fmt.Errorf("%w: %d changed to %d",
                ErrExternalPortChanged, p.portForwarded, assignedExternalPort)
}
```

The fifth argument to `AddPortMapping` is `requestedExternalPort`, and it is **`p.portForwarded`** — the port gluetun already holds — **not 0**. (`internal/natpmp/portmapping.go` writes that value straight into bytes `[6:8]` of the NAT-PMP request, exactly as RFC 6886 §3.3 renewal prescribes.) So the hypothesis that "gluetun is requesting a NEW mapping (port 0) each cycle" is **false**. gluetun asks for the same port every 45 s; the gateway refuses to honour it and returns a different one; gluetun treats that as a changed port and tears the mapping down. The bug is upstream of gluetun, in what the gateway does with a correctly-formed renewal — and that is governed by whether qBittorrent is the sole holder of its WireGuard identity.

The owner's "same gateway, different port 91 s apart" observation (`212.92.104.230 → 41369`, then `212.92.104.230 → 36345`) is consistent with this: 91 s ≈ two 45 s refresh cycles, i.e. one renewal failed (port changed → teardown → new mapping) and the next renewal to the same front-end VIP also found no lease, because between them the WireGuard session identity had been yanked away and re-established. It does **not** indicate re-requesting.

### The collision: 4 keys, 4 persistent consumers, + a rotator

- `applications/arr-stack/base/qbittorrent/deployment.yaml:258-262` — qBittorrent's gluetun uses `secretKeyRef: protonvpn-credentials / se-nl-1`.
- That secret is `protonvpn-credentials`, extracted wholesale from 1Password item `protonvpn-wireguard`, which holds **exactly four** keys: `se-nl-1`, `se-de-1`, `se-be-1`, `se-in-1` (deployment.yaml:238-257).
- Four gluetun pods are live and all read those same four keys:

```
media/qbittorrent          gluetun  se-nl-1   (rotation DISABLED — pinned)
vpn-gateway/gluetun         se-nl-1   (rotation ENABLED)
vpn-gateway/securexng       se-de-1   (rotation ENABLED)
vpn-gateway/secure-chrome   se-de-1   (rotation disabled — pinned)
```

- `vpn-rotator` CronJob runs `*/35 * * * *` and rotates the two rotation-enabled `vpn-gateway` pods across all four keys. Job log 02:00:38Z:
  `Rotating vpn-gateway/gluetun-...-pb4dh to se-nl-1 (Netherlands)` — i.e. the gateway pod stepped onto qBittorrent's key.

When `vpn-gateway/gluetun` (or `securexng`) is on `se-nl-1`, two live peers share one public key. Per WireGuard's design the server's peer entry "will be overwritten with the last endpoint to use the key" (confirmed against the protocol, not just gluetun). The two tunnels fight; Proton's load balancer sees the session move between backends (the `212.92.104.225-235` /24 the renewals bounce across is that pool); each backend reassigns a port.

### The correlation is decisive

I cross-referenced 72 h of rotation events (Loki, `{namespace="vpn-gateway"} |= "Successfully rotated and validated"`) against 72 h of log-exact port-change counts (`count_over_time({namespace="media",container="gluetun"} |= "external port changed" [5m])`), bucketed by whether any sibling pod held `se-nl-1` at each moment:

<!-- docs:gen:metric-port-churn-contention -->

**29.6 changes/hour contended, 2.3/hour free (13x)** — measured verified@2026-12-08, now DECAYED: the code this covers has changed since it was verified, so treat this as history, not a current reading. Re-run `72h of Loki rotation events cross-referenced against gluetun po…` and restamp before relying on it (`docsgen claims` names what moved).

<!-- /docs:gen:metric-port-churn-contention -->

Per-window detail (representative, all times UTC):

```
12-07 02:35 -> 03:01  holders=[se-de-1, se-nl-1]  NL-held=True   changes=17  40.1/h
12-07 03:01 -> 03:35  holders=[se-be-1, se-in-1]  NL-held=False  changes= 1   1.7/h
12-07 04:00 -> 04:35  holders=[se-be-1, se-nl-1]  NL-held=True   changes=20  33.8/h
12-07 09:00 -> 09:35  holders=[se-de-1, se-in-1]  NL-held=False  changes= 1   1.7/h
12-07 11:00 -> 16:00  holders=[se-de-1, se-in-1]  NL-held=False  changes= 0   0.0/h   (5h clean)
12-08 01:00 -> 01:35  holders=[se-de-1, se-nl-1]  NL-held=True   changes=25  42.5/h
```

Every high-churn window is a window where a sibling holds `se-nl-1`; every clean window is one where it does not — including a **5-hour stretch (11:00-16:00) with zero changes** while both siblings sat on `se-de-1`/`se-in-1`. Nothing about the qBittorrent pod itself changes between these windows (the rotator never touches it — its rotation is disabled). The only variable is sibling key contention.

### Why the Germany experiment (commit `94721ecc`) was 3× worse — and confirms the theory

Germany is **`se-de-1`**, which is held **permanently** by `secure-chrome` (pinned) **and** cycled onto by `securexng` every ~105 min. Moving qBittorrent to `se-de-1` put it into *continuous* contention with secure-chrome plus intermittent contention with securexng — denser than the ~50%-duty contention on `se-nl-1`. "17 distinct gateways / 49.4 changes/h" is exactly what heavier key-sharing predicts. The experiment that the owner thought falsified "one bad server" actually **confirms key-collision**: churn scales with how many siblings share the chosen key, not with which country it is.

### Baseline ~2/h when uncontended is normal ProtonVPN NAT-PMP noise

The 2.3/h free-window rate (and the known upstream reports #3196, #3469) is genuine Proton/NAT-PMP flakiness — refused datagrams and late-duplicate replies. gluetun maintainer qdm12 on #3469: *"Nothing I can do really, it's just the protonvpn gateway acting strange."* That residue is real but minor, and it is the only part a newer gluetun touches (see below). It is **not** the subsystem's problem; the 28/h excess from key-sharing is.

---

## Version / changelog finding

**A newer gluetun does NOT fix the churn.** I read every commit touching `internal/provider/protonvpn/portforward.go` and `internal/natpmp` between v3.41.3 and HEAD:

| Commit | Date | What it does | Relevance to churn |
|---|---|---|---|
| `95b0e858c` | 2026-09-08 | `fix(natpmp): retry on connection refused errors, like timeouts` (#3464) | Helps the **`connection refused` → port 0** hard-failure mode, **not** the churn. **Present in v3.41.4-rc1/rc2.** |
| `982cd8afd` | 2026-11-24 | `feat(port-forwarding): get the public IP again when the port forwarded changed` | Cosmetic for us (`/v1/publicip/ip` is empty on this cluster anyway). **Not** in rc2. |
| `7f31cd438` | 2026-12-01 | `fix(natpmp): share one UDP connection across requests` (#3569) | Fixes late-duplicate-reply teardowns (`expected 0x82 got 0x81`). **master only — NOT in rc2** (rc2 is 82 commits behind it). |

Checked directly: `v3.41.4-rc2`'s `KeepPortForward` is byte-for-byte the same renewal logic as v3.41.3 (`refreshTimeout=45s`, requests `p.portForwarded`, returns `ErrExternalPortChanged` on mismatch). **rc2 changes nothing about renewal semantics.** No gluetun version can resolve two pods contending for one WireGuard identity, because the overwrite happens in ProtonVPN's peer table, upstream of gluetun entirely.

**However**, a newer image is still worth taking for the *secondary* failures:
- **rc2** (released 2026-11-20) carries the #3464 refused-datagram retry — directly relevant to today's startup hard-failure (`...10.2.0.2:37148->10.2.0.1:5351: recvfrom: connection refused`, forwarded_port=0, seen at 01:53 and 01:56 today).
- **`:latest`/master** additionally carries #3569 (single-UDP-socket), which absorbs the late-duplicate teardowns that make up part of the 2/h baseline. Issue #3569's own author measured rc2 absorbing 110 refused datagrams in 24 h without dropping the port.

Recommendation on version: move to `:latest` (pinned by digest) **as a secondary improvement to the baseline noise and the connection-refused mode** — but do **not** expect it to touch the churn, and do not block the real fix on it. (Note the manifest pins v3.41.3 "because `:latest` had a breaking DNS validation change" — re-verify DNS on any bump, since `DOT`/`DOT_IPV6` are already flagged obsolete; see below.)

---

## Live vs fixed vs latent — whole subsystem

### LIVE (still hurting)

1. **Key-collision port churn (root cause).** ~28 excess changes/hour for ~46% of wall-clock time. Evidence above.
2. **Startup NAT-PMP `connection refused` → `forwarded_port=0`.** Seen today 01:53:29 and 01:56:16. qBittorrent sits firewalled with no port until recovered. The `port-sync` watchdog **did** recover it (2 restarts this pod-life; `port_sync_pf_watchdog_restarts_total 2`, and 7 over 7 d) — so the watchdog is genuinely working now, not vacuously green. #3464 (in rc2) is the upstream mitigation.
3. **Healthcheck-triggered full VPN restarts.** At 02:31:36 a `1.1.1.1:443 i/o timeout` tripped `restarting VPN because it failed to pass the healthcheck`, which stops port forwarding and re-rolls the port. `HEALTH_SUCCESS_WAIT_DURATION=60s` makes this infrequent but it is still an independent churn source on top of the collision.
4. **secure-chrome ⇄ securexng share `se-de-1`** — the *same key-sharing bug*, quieter. securexng (rotation enabled) periodically lands on `se-de-1` which secure-chrome holds permanently. No port forwarding on those pods, so it shows as connection blips rather than port churn — invisible to this dashboard but real, and it is why the Germany experiment was so bad.

### FIXED (verified, not just assumed)

1. **pf_watchdog gating on the always-empty `/v1/publicip/ip`** (commit `3ebe0785`). Now gates on `/v1/vpn/status == running`. Confirmed firing (restarts incrementing), so the recovery path that "had never run once" now runs.
2. **Non-PF-server selection** (2026-08-28). Settings summary confirms `Port forwarding only servers: yes` and `Server names: nl#316…nl#943`. Intact.
3. **vpn-rotator false-failing on `/v1/publicip/ip`** (commit `3226544f`). Rotator jobs complete green: `VPN validated: status=running, public_ip=<not reported>` — it no longer treats the empty IP as failure, and it clears `SERVER_NAMES` on rotation.
4. **Liveness probe checks the status string, not HTTP 200** (deployment.yaml:379-387). A `{"status":"crashed"}` body now fails the probe. Intact.
5. **WebUI auth / subnet whitelist = localhost + LAN only** (seed-webui-auth initContainer). Live conf shows `random_port=False`, `PortForwardingEnabled=false`, and the port-sync sidecar reaches the API without login. In sync right now (`qbittorrent_port_in_sync 1`, both at 46156).

### LATENT (will bite if touched)

1. **qBittorrent's `vpn-gateway.io/rotation: disabled` must stay disabled.** If flipped to enabled, qBittorrent would rotate across all four keys while `SERVER_NAMES` stays pinned to `NL#...` → impossible filter (country≠NL AND names=NL#) → gluetun can't select a server → the 37-restart crash-loop the comment describes. Confirmed still latent exactly as documented.
2. **The committed root-cause comment is false and will misdirect** (deployment.yaml:267-297). It attributes the churn to "ProtonVPN's rotating gateway pool with no shared lease state," concludes "no choice of country or server within ProtonVPN escapes it," and points the fix at AirVPN/PIA. That sends the next engineer into a provider migration to solve a self-inflicted key-sharing bug. This comment should be corrected (not in scope to edit here).
3. **Obsolete gluetun env vars** (startup warnings): `HEALTH_VPN_DURATION_ADDITION` and `HEALTH_VPN_DURATION_INITIAL` are now **obsolete** (silently ignored — the comment at deployment.yaml:351-356 that explains their tuning is describing dead knobs); `HEALTH_TARGET_ADDRESS` → `HEALTH_TARGET_ADDRESSES`; `DOT`/`DOT_IPV6` → `DNS_SERVER`/`DNS_UPSTREAM_IPV6`. Harmless today, but they mean the healthcheck is running on gluetun defaults, not the values the manifest thinks it set.

---

## Impact, quantified

Pulled from Mimir (`gluetun_*`, `qbittorrent_*`, `port_sync_*` scraped via the `qbittorrent-vpn` ServiceMonitor, 30 s interval) and Loki:

- **In-sync fraction, 7 d:** `avg_over_time(qbittorrent_port_in_sync[7d]) = 0.914`. qBittorrent's listen port matched the forwarded port 91% of scrapes. This **overstates** health — it misses the re-announce cost and the sub-30 s windows where the port is wrong before reconcile catches it.
- **No-port-at-all fraction, 7 d:** `avg_over_time((gluetun_forwarded_port == bool 0)[7d:1m]) = 0.082`. **8.2% of the time there is no forwarded port** (hard-failure + teardown gaps) — qBittorrent is definitively firewalled then.
- **Watchdog restarts, 7 d:** 7.
- **Change rate:** ~1,060 port changes in 72 h; **~30/h during contended windows (~46% of time), ~2/h when free.** port-sync corrects each within 2-21 s (observed 2-15 s), but every change forces a **tracker re-announce** and kills inbound connections on the old port.

**Verdict: neither "4% degraded" nor "broken."** It is **roughly half-time degraded for seeding specifically.** When uncontended (~54% of the time) it is ~98% healthy. When contended (~46%) it re-announces every ~2 minutes and inbound/seeding is effectively unreliable. Outbound (leeching — which does not need the forwarded port) works the whole time, and the **killswitch holds throughout** (no IP leak at any point). The ~1,060 re-announces/72 h is also a tracker-abuse risk — some trackers throttle or warn on excessive announces.

### Has it always been this bad? — it has been bad for months, and the owner's "recently worse" is partly right

Daily port-change counts (`sum(changes(gluetun_forwarded_port[1d]))`, metric born 2026-08-11):

```
2026-08-28  186     <- PF-only pin lands
2026-09-01  670
2026-09-04  906
2026-09-05  926     <- peak
...
2026-11-21  490
2026-11-22  524
2026-12-04  495
2026-12-05  583
2026-12-06  473
2026-12-07  477
```

The churn has been present since metrics began and ran hot (600-900/day) through early September. It never went away. The recent 470-580/day is high but not unprecedented. The owner's sense that it "got worse" most likely tracks the rotator's **API-based rotation of the vpn-gateway pods maturing** (commit `3226544f`, 2026-09-17, "add per-pod interval") — once the rotator reliably cycled two pods across all four keys every 35 min, the `se-nl-1` collision became a steady ~50%-duty event. Before that the failure mode was the hard VPN outage (impossible filter), not churn. **Confirmed: not new, but the specific churn regime stabilised mid-September.**

---

## Ranked options

### Option 1 — Dedicated WireGuard key per persistent pod (BEST; stays on ProtonVPN)

Create additional WireGuard configs in the ProtonVPN panel (each gets its **own** key pair), add them to the `protonvpn-wireguard` 1Password item, and give qBittorrent a key that **nothing else uses and the rotator never selects**. ProtonVPN allows multiple simultaneous WireGuard configs per account, so this needs no plan change and no provider change.

- **Evidence it works:** the free-window rate is 2.3/h — i.e. when qBittorrent is the sole holder of its key, Proton port forwarding is already stable. Remove the contention and you are permanently in that regime.
- **Also:** exclude qBittorrent's key from the rotator's `get_available_servers()` pool (`infrastructure/base/vpn-gateway/rotation/configmap-script.yaml`), and give the other persistent pods their own keys too, so secure-chrome⇄securexng (issue LIVE-4) stops colliding as well.
- **Cost:** a few minutes in the Proton panel + 1Password + a manifest key reference. No downtime beyond one pod restart.
- **Risk:** none to the architecture; this is what WireGuard requires (one key = one peer).

### Option 2 — Reserve `se-nl-1` for qBittorrent; shrink the rotator pool (GOOD; minimal change)

Keep four keys, but remove `se-nl-1` from the rotator's available-server list so only qBittorrent uses it. The rotator then cycles the vpn-gateway pods over `se-de-1`/`se-be-1`/`se-in-1` only.

- **Pro:** one config change, no Proton panel work.
- **Con:** does not fix secure-chrome⇄securexng on `se-de-1` (that collision remains); and it permanently removes one key from the rotation pool, reducing rotation diversity to three. It is a patch, not the clean fix.

### Option 3 — Stop rotating the vpn-gateway pods entirely (SIMPLEST; blunt)

Set `securexng` rotation to disabled and pin each vpn-gateway pod to a distinct key. No rotation → no collisions.

- **Pro:** trivially correct; removes the entire bug class.
- **Con:** loses whatever the rotation was for (IP diversity / soak testing). Only choose this if rotation isn't actually required.

### Option 4 — Upgrade gluetun to `:latest` (COMPLEMENTARY, not a fix for the churn)

Pin `qmcgaw/gluetun:latest` by digest to pick up #3464 (refused-datagram retry) and #3569 (single UDP socket).

- **Pro:** reduces the ~2/h baseline noise and the `connection refused` → port-0 startup failures.
- **Con:** does **nothing** for the collision churn (renewal logic unchanged in rc2; the fix is in master). Re-verify DNS after the bump (the reason v3.41.3 was pinned) and migrate the obsolete env vars. Do this *alongside* Option 1, never *instead of* it.

### Option 5 — Switch VPN provider to AirVPN or PIA (NOT NECESSARY)

The manifest comment recommends this. It would also fix the churn — but only because a new provider means new, unshared keys, which is exactly what Option 1 achieves on ProtonVPN for free. **Staying on ProtonVPN is fully viable**; the churn is not a ProtonVPN limitation. AirVPN's static reserved port is a genuine nice-to-have (no re-announces ever), but it is a *preference*, not a remedy, and it is the most disruptive option (new account, new secret plumbing, re-validate killswitch/PF). Recommend only if the owner wants static ports for their own sake.

---

## What the owner got wrong (plainly)

1. **"ProtonVPN answers NAT-PMP from a rotating gateway pool with no shared lease state, and no ProtonVPN server escapes it."** Wrong — or at best a description of the symptom, not the cause. The churn is gated 13:1 on whether a *sibling pod in your own cluster* is holding the same WireGuard key. When the key is uncontended the rate is 2.3/h and a 5-hour zero-change stretch occurs. The gateways rotate because the *session* is being stolen, not because Proton has no lease state.
2. **"gluetun is requesting a NEW mapping each cycle rather than renewing."** Wrong — refuted from source. `KeepPortForward` requests `p.portForwarded` (the held port), per RFC 6886 renewal. gluetun renews correctly; the gateway refuses the renewal because the peer identity moved.
3. **Germany being 3× worse "proves it's ProtonVPN architecture."** Backwards — Germany (`se-de-1`) is permanently held by secure-chrome, so it is *more* contended than `se-nl-1`. The experiment confirms key-collision, it does not rule it out.
4. **The implicit framing that a provider switch is "the real fix."** Unnecessary. The real fix is one dedicated key, and it stays on ProtonVPN.

---

## Appendix — commands used (reproducible)

```bash
# live port-change count & distinct gateways
kubectl logs -n media deploy/qbittorrent -c gluetun | grep -c "external port changed"
kubectl logs -n media deploy/qbittorrent -c gluetun | grep "gateway external IPv4" | awk '{print $NF}' | sort | uniq -c

# which key each gluetun pod uses
kubectl get deploy -n vpn-gateway -o json | jq -r '...WIREGUARD_PRIVATE_KEY...'

# rotation timeline (Loki, port-forward svc/loki 3100)
{namespace="vpn-gateway"} |= "Successfully rotated and validated"

# churn correlated with se-nl-1 contention (Mimir + Loki, X-Scope-OrgID: anonymous)
sum(count_over_time({namespace="media",container="gluetun"} |= "external port changed" [5m]))

# impact (Mimir)
avg_over_time(qbittorrent_port_in_sync[7d])                 # 0.914
avg_over_time((gluetun_forwarded_port == bool 0)[7d:1m])    # 0.082
increase(port_sync_pf_watchdog_restarts_total[7d])          # 7

# upstream source read at exact tags
curl https://raw.githubusercontent.com/qdm12/gluetun/v3.41.3/internal/provider/protonvpn/portforward.go
curl https://raw.githubusercontent.com/qdm12/gluetun/v3.41.4-rc2/internal/provider/protonvpn/portforward.go
gh api "repos/qdm12/gluetun/commits?path=internal/natpmp"
```

---

## Related Issues

<!-- Beads tracking for this doc -->
- Upstream: qdm12/gluetun #3196, #3469 (ProtonVPN port churn, maintainer: "protonvpn gateway acting strange"), #3464 (refused-datagram retry), #3569 (single UDP socket).
