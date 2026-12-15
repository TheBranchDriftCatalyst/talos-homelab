#!/bin/bash
# Launch wrapper for Google Chrome inside the Selkies session.
set -euo pipefail

CHROME_PROFILE=/config/.config/google-chrome

# DROP TO abc BEFORE LAUNCHING, and this is the difference between working and not.
# The container runs as ROOT (no runAsUser; linuxserver's s6 init normally drops to abc for
# the app), and a custom /defaults/autostart bypasses that drop -- so Chrome inherited uid 0
# and refused to start at all:
#
#   ERROR:zygote_host_impl_linux.cc: Running as root without --no-sandbox is not supported.
#
# It logged NOTHING to the container log and simply never appeared, which reads as "Selkies
# is broken" rather than "the browser exited immediately".
#
# --no-sandbox would also "fix" it, and is the wrong fix: the sandbox is a real security
# boundary and this is a browser whose entire purpose is isolated browsing through a VPN.
# Dropping privileges keeps it.
if [ "$(id -u)" = "0" ]; then
  mkdir -p "$CHROME_PROFILE"
  chown -R abc:abc /config/.config 2> /dev/null || true
  exec s6-setuidgid abc "$0" "$@"
fi

# NO RENDERING FLAGS, deliberately. The Chromium image proved what they cost: --disable-gpu
# together with --disable-software-rasterizer left the browser with NO rasterizer at all, so
# every page painted blank white on a desktop that composited perfectly. Chrome selects a
# working rasterizer by itself. Add nothing here without a measured reason.
exec google-chrome \
  --user-data-dir="$CHROME_PROFILE" \
  --no-first-run \
  --no-default-browser-check
