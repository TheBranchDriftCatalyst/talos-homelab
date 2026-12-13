# VPN gateway

![Two live VPN egress paths](../../../docs/02-architecture/vpn-egress.png)

[Edit the PlantUML diagram](../../../docs/02-architecture/vpn-egress.puml)

## Home LAN proxy

Use **HTTPS proxy** mode with `https://vpn-gateway.talos00:443` on a device
that trusts the homelab CA. Enter username `vpn` when prompted. A plain HTTP
proxy setting, SOCKS client or browser address bar will not establish this
TLS proxy connection. The TLS session to the proxy wraps HTTP CONNECT.
For HTTPS sites the browser separately verifies the destination certificate.

Copy the generated password on the admin Mac without printing it.

```sh
kubectl -n vpn-gateway get secret lan-proxy-login -o jsonpath='{.data.password}' | base64 -d | pbcopy
```

Use a password manager for client enrollment. Keep credentials out of Git,
shell history and URLs. For a manual check, export the public CA certificate
from the cluster and let curl prompt for the password.

```sh
mkdir -p ~/.config/catalyst-vpn
kubectl -n vpn-gateway get secret lan-proxy-tls -o jsonpath='{.data.ca\.crt}' | base64 -d > ~/.config/catalyst-vpn/homelab-ca.crt
curl --proxy-cacert ~/.config/catalyst-vpn/homelab-ca.crt --proxy https://vpn-gateway.talos00:443 --proxy-user vpn https://api.ipify.org
```

Traefik matches the exact TLS server name and permits sources on
`192.168.1.0/24`. HAProxy terminates TLS, challenges every request and strips
the proxy credential before forwarding to Gluetun. Web destinations must use
DNS names and either HTTP port 80 or CONNECT port 443. The hostname filter
does not validate the final DNS answer. Keep the gateway firewall and
client egress policy intact. There is no LAN access to the raw Gluetun
HTTP, SOCKS or control listeners through this route.

The shared login is generated once by External Secrets. To revoke it, delete
the generated Secret and verify that the controller creates a replacement.
Restart the LAN frontend to end existing sessions. The pod also detects
projected certificate and password changes via its liveness check.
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
