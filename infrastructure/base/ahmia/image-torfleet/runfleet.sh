#!/bin/bash
# Start NUM_INSTANCES independent tor clients, each fronted by a privoxy HTTP proxy.
#
# Modelled on upstream torfleet/runfleet.sh with its host-specific parts dropped: the
# AppArmor profile edit in upstream's README applies to Ubuntu hosts and is meaningless
# in a container.
#
# PAIRING IS POSITIONAL: instance i gets tor SOCKS on BASE_SOCKS_PORT+i and privoxy HTTP
# on BASE_HTTP_PORT+i, and the crawler's hardcoded list addresses BASE_HTTP_PORT+i
# directly. Change the base ports here and the crawler's patched range stops pointing at
# anything -- silently, with a high failure rate as the only symptom.
set -euo pipefail

: "${NUM_INSTANCES:=25}"
: "${BASE_SOCKS_PORT:=19050}"
: "${BASE_HTTP_PORT:=15000}"

FLEET_DIR=/fleet
mkdir -p "$FLEET_DIR"

echo "starting ${NUM_INSTANCES} tor+privoxy pairs (socks from ${BASE_SOCKS_PORT}, http from ${BASE_HTTP_PORT})"

for ((i = 0; i < NUM_INSTANCES; i++)); do
  socks_port=$((BASE_SOCKS_PORT + i))
  http_port=$((BASE_HTTP_PORT + i))
  inst="$FLEET_DIR/i$i"
  mkdir -p "$inst/tor"
  # tor insists on 0700 for its DataDirectory and refuses to start otherwise.
  chmod 0700 "$inst/tor"

  cat > "$inst/torrc" << TORRC
SocksPort 127.0.0.1:${socks_port}
DataDirectory ${inst}/tor
# Each instance keeps its OWN circuits. Shared guards would make the "fleet" one circuit
# wearing ${NUM_INSTANCES} hats -- which the verification step checks for explicitly.
NewCircuitPeriod 300
MaxCircuitDirtiness 600
# No control port: these bind to loopback only, and the pod is the security boundary.
Log notice stdout
TORRC

  cat > "$inst/privoxy.conf" << PRIVOXY
listen-address 127.0.0.1:${http_port}
forward-socks5t / 127.0.0.1:${socks_port} .
# NO FILTERING. privoxy is a protocol adapter here, not a filter; enabling its actions
# would silently rewrite crawled content, which is the opposite of what an indexer wants.
toggle 0
enable-remote-toggle 0
enable-edit-actions 0
logdir ${inst}
logfile privoxy.log
PRIVOXY

  tor -f "$inst/torrc" > "$inst/tor.log" 2>&1 &
  privoxy --no-daemon "$inst/privoxy.conf" > "$inst/privoxy.out" 2>&1 &
done

echo "all ${NUM_INSTANCES} pairs launched; waiting for first circuits"

# REPORT WHEN THE FLEET IS GENUINELY USABLE, not when the processes exist. privoxy
# accepts connections immediately, so process liveness says nothing about whether a
# circuit is built -- the crawler waits on a real request for the same reason.
for _ in $(seq 1 60); do
  ready=0
  for ((i = 0; i < NUM_INSTANCES; i++)); do
    if curl -s -x "http://127.0.0.1:$((BASE_HTTP_PORT + i))" --connect-timeout 3 \
      -o /dev/null https://check.torproject.org/api/ip 2> /dev/null; then
      ready=$((ready + 1))
    fi
  done
  echo "fleet ready: ${ready}/${NUM_INSTANCES}"
  [ "$ready" -ge 1 ] && break
  sleep 10
done

# Hold the container open and let the supervised children run. `wait -n` would return on
# the FIRST child exit; one tor restarting must not take the whole fleet down.
wait
