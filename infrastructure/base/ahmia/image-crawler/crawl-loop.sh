#!/bin/sh
# Continuous crawl loop for the Ahmia Scrapy spider.
#
# A LOOP, NOT A CRONJOB, and the fleet is the reason: 25 Tor circuits take one to two
# minutes to bootstrap, so a CronJob would spend a large share of every run rebuilding
# the very thing that makes the run possible. The fleet stays warm in its sidecar; this
# only re-crawls.
set -eu

: "${DEPTH_LIMIT:=3}"
: "${CRAWL_INTERVAL:=3600}"
: "${FLEET_PORT:=15000}"

# WAIT ON A REAL REQUEST, NOT AN OPEN PORT. privoxy accepts connections the moment it
# starts -- well before the tor instance behind it has built a circuit -- so a port check
# would pass against a fleet that cannot actually fetch anything, and the first crawl
# would produce a wall of failures that read as crawl errors rather than a startup race.
echo "waiting for the tor fleet on 127.0.0.1:${FLEET_PORT}..."
until curl -s -x "http://127.0.0.1:${FLEET_PORT}" --connect-timeout 5 -o /dev/null \
  https://check.torproject.org/api/ip 2> /dev/null; do
  sleep 10
done
echo "fleet is answering; starting crawl loop"

while true; do
  echo "=== crawl start $(date -u +%FT%TZ) depth=${DEPTH_LIMIT} ==="
  # DO NOT let one bad crawl kill the container. Under `set -e` a single non-zero run
  # would exit, Kubernetes would restart the pod, and that drops the sidecar fleet's 25
  # circuits along with it -- turning a transient crawl error into a two-minute outage.
  scrapy crawl ahmia-tor -s "DEPTH_LIMIT=${DEPTH_LIMIT}" || echo "crawl exited non-zero; continuing"
  echo "=== crawl end $(date -u +%FT%TZ); sleeping ${CRAWL_INTERVAL}s ==="
  sleep "${CRAWL_INTERVAL}"
done
