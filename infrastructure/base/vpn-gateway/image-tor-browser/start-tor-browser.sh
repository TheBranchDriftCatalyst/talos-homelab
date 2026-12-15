#!/bin/bash
# Launch wrapper for Tor Browser inside the Selkies session.
set -euo pipefail

TB_HOME=/config/tor-browser

# FIRST-RUN COPY, not a symlink. Tor Browser writes its profile, bundled tor state and
# update metadata INSIDE its own directory, so pointing it at the read-only /opt copy fails
# in confusing ways. Copying once into /config gives it a writable home that persists on the
# PVC, while /opt stays pristine for comparison after an image bump.
if [ ! -x "${TB_HOME}/Browser/start-tor-browser" ]; then
  mkdir -p "${TB_HOME}"
  cp -a /opt/tor-browser/. "${TB_HOME}/"
fi

cd "${TB_HOME}"

# --detach=0 keeps the process in the foreground so s6 supervises it; if it exits the
# container restarts rather than leaving an empty desktop that looks healthy.
#
# EGRESS: this pod carries vpn-gateway.io/egress=proxy, so ALL its traffic -- including
# Tor's connections to its entry guards -- leaves through the shared VPN gateway. That is
# deliberate: you -> VPN -> Tor. The ISP cannot see Tor usage and Tor's guards see Proton's
# exit rather than this house. The cost is a second hop of latency, and Proton can tell that
# someone behind that exit uses Tor.
exec ./Browser/start-tor-browser --detach=0 --verbose
