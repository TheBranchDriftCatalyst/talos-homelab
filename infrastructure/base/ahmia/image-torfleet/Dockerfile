# The Tor fleet: N independent tor clients, each fronted by a privoxy HTTP proxy.
#
# WHY PRIVOXY EXISTS HERE, since it looks redundant: Scrapy speaks HTTP-proxy and tor
# speaks SOCKS5, and privoxy is the adapter between them. That is its ONLY job in this
# stack -- none of its content-filtering features are used, and nothing else in this
# cluster should grow a privoxy, because gluetun already provides HTTP proxying and
# Pi-hole already does DNS-level filtering.
#
# AND TOR'S OWN HTTPTunnelPort CANNOT REPLACE IT, which is the obvious simplification and
# does not work: HTTPTunnelPort is CONNECT-only, while most .onion sites are plain
# http:// and Scrapy sends those to an HTTP proxy as ordinary forward requests, not
# CONNECT. Upstream Ahmia ships privoxy for exactly this reason.
#
# WHY A FLEET AT ALL: this is the real crawl-diversity knob. Each pair is an independent
# Tor circuit, and Scrapy pins a domain to one client so a site sees a consistent peer.
# Rotating the VPN exit underneath would NOT achieve this -- onion services never see the
# client IP at all.
FROM debian:trixie-slim

RUN set -eux; \
    apt-get update; \
    apt-get install --no-install-recommends -y tor privoxy ca-certificates curl netcat-openbsd; \
    apt-get clean; \
    find /var/lib/apt/lists -mindepth 1 -delete

# MUST MATCH image-crawler's FLEET_SIZE. The crawler's proxy list is generated from its
# own build arg, so a mismatch here means it addresses ports nothing is listening on --
# silently, with the only symptom being a high failure rate.
ENV NUM_INSTANCES=25 \
    BASE_SOCKS_PORT=19050 \
    BASE_HTTP_PORT=15000

COPY --chmod=755 runfleet.sh /usr/local/bin/runfleet.sh

# tor refuses to run as root. debian-tor is created by the tor package.
RUN mkdir -p /fleet && chown -R debian-tor:debian-tor /fleet
USER debian-tor
WORKDIR /fleet

ENTRYPOINT ["/usr/local/bin/runfleet.sh"]
