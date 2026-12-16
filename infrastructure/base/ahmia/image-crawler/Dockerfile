# Ahmia crawler, built from UPSTREAM source.
#
# WHY NOT THE PREBUILT IMAGES. Ahmia-Docker's compose runs
# dapperblondie/ahmia-{crawler,index}:5.0, last pushed 2024-08-08 with a few hundred
# pulls, against an upstream that moved on 2026-12-08 -- roughly 28 months of drift from
# a low-traffic account, on the one component whose entire job is fetching hostile
# content. That compose also ships NO TOR SERVICE AT ALL despite its README claiming
# five, and its own README admits the frontend "is not ready yet". It is a useful
# topology reference and not a source of binaries.
FROM python:3.12-slim-trixie

# PINNED, never floating. An unpinned crawler means nobody can say which code is running,
# and a pinned ref is the thing Renovate can track. Same rule as image-tor-browser.
ARG AHMIA_REF=b6a75e6beac4

# MUST MATCH image-torfleet's NUM_INSTANCES exactly.
ARG FLEET_SIZE=25

RUN set -eux; \
    apt-get update; \
    apt-get install --no-install-recommends -y git ca-certificates build-essential curl; \
    git clone https://github.com/ahmia/ahmia-crawler /src; \
    cd /src; git checkout "${AHMIA_REF}"; \
    pip install --no-cache-dir -r requirements.txt; \
    apt-get purge -y build-essential git; \
    apt-get autoremove -y; \
    apt-get clean; \
    find /var/lib/apt/lists -mindepth 1 -delete

# THE PROXY LIST IS HARDCODED UPSTREAM AND MUST BE PATCHED TO THE FLEET SIZE:
#   HTTP_PROXY_TOR_PROXIES = [f"http://localhost:150{i:02}" for i in range(0, 100)]
# It is not env-configurable, and `localhost` is the reason the crawler and the fleet
# have to share a network namespace -- i.e. live in one pod.
#
# THE GREP IS NOT OPTIONAL. sed exits 0 when it matches nothing, so an upstream refactor
# of that line would leave the range at 100 SILENTLY, and the crawler would then send
# three of every four requests to dead ports while looking perfectly healthy. Fail the
# BUILD instead, where it is cheap to notice.
RUN set -eux; \
    f=/src/ahmia/ahmia/settings.py; \
    sed -i "s/range(0, 100)/range(0, ${FLEET_SIZE})/" "$f"; \
    grep -q "range(0, ${FLEET_SIZE})" "$f" || { echo "FATAL: proxy range patch did not apply; upstream settings.py changed"; exit 1; }; \
    ! grep -q "range(0, 100)" "$f" || { echo "FATAL: original range(0, 100) still present"; exit 1; }; \
    grep -n "HTTP_PROXY_TOR_PROXIES" "$f"

WORKDIR /src/ahmia
COPY --chmod=755 crawl-loop.sh /usr/local/bin/crawl-loop.sh
ENTRYPOINT ["/usr/local/bin/crawl-loop.sh"]
