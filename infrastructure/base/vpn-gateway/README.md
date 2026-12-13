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
with the manual checks below. The panel uses ipify over the Gluetun HTTP
proxy to check the shared exit every five minutes while healthy.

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
the destination to Gluetun over HTTP CONNECT. UDP and BIND are disabled.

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
the proxy credential before forwarding to Gluetun. Web destinations must use
DNS names and either HTTP port 80 or CONNECT port 443. The hostname filter
does not validate the final DNS answer. Keep the gateway firewall and
client egress policy intact. There is no LAN access to the raw Gluetun
HTTP, SOCKS or control listeners through this route.

To rotate a password, edit the corresponding Login in 1Password. External
Secrets polls every five minutes. Allow time for Kubernetes to refresh the
mounted files. SOCKS5 reads the files on each new handshake. HAProxy detects
changes via its liveness probe and restarts. To revoke established sessions
immediately after sync, restart the corresponding deployment.

A LAN device with a manually configured proxy may use direct connections for
other protocols. The two cluster clients below have an additional egress policy.

## Shared application exit

Secure Chrome and SecureXNG use the same internal HTTP proxy. The gateway
owns the VPNConsumer, key, tunnel and 24-hour rotation. Both apps share the
exit IP and a rotation can interrupt both. qBittorrent has its own tunnel
and port forwarding in media.

Each client reads GLUETUN_SERVICE_HOST during initialization and connects
to the gluetun ClusterIP on 8080. Restart both clients if that Service is
recreated with a new IP. Chrome loads a mandatory policy and SearXNG uses
outgoing.proxies. The proxy resolves target hostnames. The client egress
policy permits only the gateway backend TCP port 8888. Keep that policy
installed before adding any clients. Never expose the proxy through a LAN
or public route.

A future nested chain can run behind this Service once its proxy and
isolation checks pass. The live backend currently uses one Proton hop.

## Architecture

```mermaid
flowchart TB
    svc["Service gluetun (ClusterIP)<br/>1080 to 1080 · 8080 to 8888<br/>9999 to 9999 · 8000 to 8000"]

    subgraph pod["VPN gateway pod — ns vpn-gateway, one shared network namespace"]
        direction TB
        gluetun["gluetun (qmcgaw/gluetun:v3.41.3)<br/>WireGuard client + killswitch<br/>HTTP proxy :8888 · control :8000 · health :9999"]
        socks["socks5-proxy<br/>SOCKS5 :1080, REQUIRE_AUTH=false"]
        exporter["gluetun-exporter<br/>metrics :9091"]
        tun["tun0<br/>WireGuard tunnel"]
        gluetun --> tun
        socks --> tun
        exporter -->|"polls control API :8000"| gluetun
    end

    proton["ProtonVPN exit"]
    svc --> gluetun
    svc --> socks
    tun --> proton
```

- `SHADOWSOCKS` is `off`; only the HTTP proxy and the sidecar SOCKS5 proxy are live.
- The operator selects a server from the configured gateway country pool.
- The search and browser clients have no private WireGuard keys.
- The internal HTTP and SOCKS listeners are cluster services. Trusted
  in-cluster consumers bypass LAN authentication.

## Troubleshooting

Check [Catalyst VPN](https://catalyst-vpn.talos00/) for the two managed
tunnels. For an authentication failure check the LAN source subnet, certificate
trust and Secret generation. A 407 challenge is expected without credentials.
A 403 indicates a destination outside the web policy. The proxy itself has
no independent VPN tunnel.

```sh
kubectl -n vpn-gateway get deploy,networkpolicy,certificate,externalsecret
kubectl get vpnconsumer -A
kubectl -n vpn-gateway exec deploy/gluetun -c gluetun -- wget -qO- http://localhost:8000/v1/vpn/status
```

Keep `proxy-clients.yaml` in place during migrations. If the proxy is
unavailable, restore the gateway and verify its exit before serving traffic.
Do not loosen the egress policy to work around a proxy outage.
