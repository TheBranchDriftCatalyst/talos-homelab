# VPN gateway

![Two live VPN egress paths](../../../docs/02-architecture/vpn-egress.png)

[Edit the PlantUML diagram](../../../docs/02-architecture/vpn-egress.puml)

## Gateway telemetry

The [VPN panel](https://catalyst-vpn.talos00/#gateway) shows the two LAN
listeners and both egress paths. The operator samples aggregate counters
on TCP 9095 every 15 seconds. This port is restricted by NetworkPolicy
to the operator and stays off the LAN. The chart keeps 15 minutes in memory.
Listener restarts reset totals. Panel restarts reset chart history.

A ready pod can still have a routing problem. Compare the shared public IP
with the manual checks below. Each fresh gateway proof includes a tunneled
DNS query, both handshakes and the public IP reported by Cloudflare over TLS.
Compare it with the independent ipify response from both LAN listeners.

## Home LAN proxy

Use **HTTPS proxy** mode with `https://vpn-gateway.talos00:443` on a device
that trusts the homelab CA. Enter username `vpn` when prompted. A plain HTTP
proxy setting, SOCKS client or browser address bar will not establish this
TLS proxy connection. The TLS session to the proxy wraps HTTP CONNECT.
For HTTPS sites the browser separately verifies the destination certificate.

Use the **catalyst-eso** vault in 1Password. Both logins use username
`vpn` and have independent passwords.

| Proxy | 1Password Login | Endpoint |
| --- | --- | --- |
| HTTPS | `vpn-gateway-https` | `https://vpn-gateway.talos00:443` |
| SOCKS5 | `vpn-gateway-socks5` | `socks5h://vpn-gateway.talos00:1080` |

For SOCKS5 enable proxy DNS in your client. Standard SOCKS5 transmits its
login in cleartext. Use it only on the trusted home LAN and never reuse the
HTTPS password. The adapter binds via hostPort on talos00 (192.168.1.54).
NetworkPolicy and the adapter restrict clients to 192.168.1.0/24.
Only TCP CONNECT to ports 80 and 443 is supported. The adapter passes
the destination to the shared gateway over HTTP CONNECT. UDP and BIND are disabled.

Use a password manager for client enrollment. Keep credentials out of Git,
shell history and URLs. For a manual check, export the public CA certificate
from the cluster and let curl prompt for the password.

```sh
mkdir -p ~/.config/catalyst-vpn
kubectl -n vpn-gateway get secret lan-proxy-tls -o jsonpath='{.data.ca\.crt}' | base64 -d > ~/.config/catalyst-vpn/homelab-ca.crt
curl --proxy-cacert ~/.config/catalyst-vpn/homelab-ca.crt --proxy https://vpn-gateway.talos00:443 --proxy-user vpn https://api.ipify.org
curl --proxy socks5h://vpn-gateway.talos00:1080 --proxy-user vpn https://api.ipify.org
```

Traefik matches the exact TLS server name and permits sources on
`192.168.1.0/24`. HAProxy terminates TLS, challenges every request and strips
the proxy credential before forwarding to the gateway. Web destinations must use
DNS names and either HTTP port 80 or CONNECT port 443. The gateway checks the destination again after
resolution inside the final hop. Keep the client egress policy intact.
The internal HTTP listener is restricted to approved proxy clients.

To rotate a password, edit the corresponding Login in 1Password. External
Secrets polls every five minutes. Allow time for Kubernetes to refresh the
mounted files. SOCKS5 reads the files on each new handshake. HAProxy detects
changes via its liveness probe and restarts. To revoke established sessions
immediately after sync, restart the corresponding deployment.

A LAN device with a manually configured proxy may use direct connections for
other protocols. The two cluster clients below have an additional egress policy.

## Shared application exit

Secure Chrome and SecureXNG use the same internal HTTP proxy. The two apps
and both LAN listeners connect to the existing `gluetun` ClusterIP on TCP
8080 using `GLUETUN_SERVICE_HOST`. The name is retained for compatibility.
Keep the Service in place so the existing clients retain its IP. Only
`shared-chain-0:8080` can receive client egress. The gateway resolves target
names using Proton DNS through the exit.

## Architecture

```mermaid
flowchart LR
  browsers[Secure Chrome + SecureXNG] --> svc[gluetun Service 8080]
  lan[LAN HTTPS + SOCKS5] --> svc
  svc --> gw[shared-chain-0]
  gw -->|Outer WireGuard| ch[CH #704]
  ch -->|Inner WireGuard| ro[RO #217 / #26 / #188]
  ro --> net[Internet]
  qb[qBittorrent] --> private[Private Gluetun]
  private --> net
```

The physical link permits UDP to the Swiss entry only. The gateway sends
the inner tunnel over that entry to a Romanian peer. Both peers belong
to Proton. The final peer changes every 24 hours from VPNChain creation.
Connections close while the previous lease drains and the new peer proves
its identity, country and source range. Clients must retry. An unavailable
peer or failed check blocks proxy traffic. There is no direct fallback.

The [operator bundle](../protonvpn-cert-manager/shared-chain.yaml) owns
the gateway, policy, leases and two provider grants. Gateway profile Secrets
`shared-proton-ch-v1` and `shared-proton-ro-v1` contain two dedicated Proton
identities issued independently of qBittorrent. The final Secret stores
one file per peer in rotation order. Keep peer keys, endpoint IPs and
approved NAT prefixes aligned with the catalog and independent observations.

### Replacement and recovery

The v1 profiles and the dedicated `shared-chain-client` and
`shared-chain-server` mTLS certificates expire **2027-12-15 02:03 UTC**.
Back up the four immutable Secrets securely outside Git. Check the expiry
alert after reissuing. Rotating the exit does not renew credentials.

For replacement, issue two fresh Proton keys in dedicated, retained slots
using credential-only VPNConsumers. Retire the temporary consumers and
verify their claims have been released. Never reuse a live key. Create
immutable, versioned Secret bundles outside Git. Include the country,
operator and valid-until annotations. Verify all peers before switching.
The mTLS pair uses an isolated CA, server SAN `gateway.chain.internal`
and separate serverAuth and clientAuth leaf certificates.

Use the operator's `deploy/chain/README.md` drain and replacement procedure.
Disable the chain, wait for lease expiry and release, then scale the
StatefulSet to zero via GitOps. Change the complete bundle together, then
restore one replica and enable leases. Roll back with the same procedure
using a known good, unexpired bundle. Verify the public IP on both
listeners after recovery. qBittorrent keeps its own 8-hour rotation and
forwarded port in `media`.

## Troubleshooting

Check [Catalyst VPN](https://catalyst-vpn.talos00/) for the two managed
tunnels. For an authentication failure check the LAN source subnet, certificate
trust and Secret generation. A 407 challenge is expected without credentials.
A 403 indicates a destination outside the web policy. The proxy itself has
no independent VPN tunnel.

```sh
kubectl -n vpn-gateway get deploy,networkpolicy,certificate,externalsecret
kubectl get vpnconsumer -A
kubectl -n vpn-gateway get vpnchain shared-chain -o yaml
kubectl -n vpn-gateway get endpointslice -l kubernetes.io/service-name=gluetun
```

Keep `proxy-clients.yaml` in place during migrations. If the proxy is
unavailable, restore the gateway and verify its exit before serving traffic.
Do not loosen the egress policy to work around a proxy outage.
