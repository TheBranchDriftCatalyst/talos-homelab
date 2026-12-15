# Tor Browser on the linuxserver Selkies base.
#
# WHY WE BUILD THIS RATHER THAN PULL ONE. Both prebuilt Tor Browser images on Docker Hub are
# unusable for the purpose:
#   domistyle/tor-browser  last pushed 2026-05-11, ships 15.0.13
#   jess/tor-browser       last pushed 2020-07-01
# against an upstream of 16.0.4. For most software a stale image is untidy; for Tor Browser
# it is self-defeating -- browser exploits ARE the primary deanonymisation vector and the
# release cadence exists to close them. A seven-month-old Tor Browser offers the FEELING of
# anonymity over a known-vulnerable attack surface.
#
# WHY NOT linuxserver/firefox + a Tor SOCKS proxy, which is the cheaper obvious option.
# Tor Browser's protection is not "Firefox with privacy settings turned up" -- it is
# UNIFORMITY: letterboxed window dimensions, a fixed font whitelist, canvas/WebGL blocking,
# one identical user-agent, so every user looks alike. Firefox-over-SOCKS gives Tor ROUTING
# with a UNIQUE fingerprint -- anonymous at the network layer, trackable at the browser
# layer, which is worse than not bothering because it feels like it worked.
#
# The Selkies base is deliberate: the same stack secure-chrome runs on, so audio, clipboard,
# webcam and the WebRTC display work identically with no extra wiring.
FROM lscr.io/linuxserver/baseimage-selkies:debiantrixie

# Pinned, and Renovate tracks it. Never float this: an unpinned Tor Browser means nobody can
# say which version is running, which is the thing that matters most about it.
ARG TOR_VERSION=16.0.4

RUN set -eux; \
    apt-get update; \
    apt-get install --no-install-recommends -y \
        ca-certificates curl xz-utils libdbus-glib-1-2 libgtk-3-0 libasound2t64; \
    mkdir -p /opt/tor-browser; \
    curl -fsSL -o /tmp/tb.tar.xz \
      "https://dist.torproject.org/torbrowser/${TOR_VERSION}/tor-browser-linux-x86_64-${TOR_VERSION}.tar.xz"; \
    tar -xJf /tmp/tb.tar.xz -C /opt/tor-browser --strip-components=1; \
    rm -f /tmp/tb.tar.xz; \
    chown -R 1000:1000 /opt/tor-browser; \
    apt-get clean; \
    rm -rf /var/lib/apt/lists/* /tmp/* /var/tmp/*

COPY --chmod=755 start-tor-browser.sh /usr/local/bin/start-tor-browser.sh
RUN mkdir -p /defaults && \
    printf '%s\n' '#!/bin/bash' 'exec /usr/local/bin/start-tor-browser.sh' > /defaults/autostart && \
    chmod +x /defaults/autostart

ENV TITLE="Tor Browser"
