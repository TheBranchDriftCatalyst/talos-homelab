#!/bin/bash
# Launch wrapper for Google Chrome inside the Selkies session.
#
# MIRRORS upstream linuxserver/chromium's own /usr/bin/wrapped-chromium rather than
# inventing a launch line. Every flag below is there because the reference implementation
# that works in this exact base image uses it.
set -euo pipefail

CHROME_PROFILE=/config/.config/google-chrome

# Drop to abc: the container runs as root (no runAsUser; s6 normally drops for the app, and
# a custom autostart bypasses that), and Chrome refuses to run as root.
if [ "$(id -u)" = "0" ]; then
  mkdir -p "$CHROME_PROFILE"
  chown -R abc:abc /config/.config 2> /dev/null || true
  exec s6-setuidgid abc "$0" "$@"
fi

# A crashed session leaves Singleton* lockfiles that make the next start silently abort.
if ! pgrep -x chrome > /dev/null 2>&1; then
  rm -f "$CHROME_PROFILE"/Singleton* 2> /dev/null || true
fi

exec google-chrome \
  --user-data-dir="$CHROME_PROFILE" \
  `# REQUIRED IN THIS CONTAINER, and I was wrong to resist it. Chrome's setuid sandbox` \
  `# needs to create namespaces, which this pod cannot do:` \
  `#   Failed to move to new namespace ... errno = Operation not permitted` \
  `#   FATAL: Zygote process exited prematurely (failed to move to new namespaces)` \
  `# Chrome then exits instantly with nothing in the container log, so the desktop simply` \
  `# shows no browser. Upstream wrapped-chromium passes this same flag for the same reason;` \
  `# granting SYS_ADMIN instead would be a far larger privilege than it removes. The` \
  `# isolation that remains is the container, the pod's own netns and the VPN egress.` \
  --no-sandbox \
  `# Avoids a kernel keyring dependency that does not exist here. Without it Chrome cannot` \
  `# read or write saved passwords -- the same class of failure that made the migrated` \
  `# Chromium profile's Login Data undecryptable.` \
  --password-store=basic \
  `# Auto-update is removed from the image, so suppress the nag it would otherwise show.` \
  --simulate-outdated-no-au='Tue, 31 Dec 2099 23:59:59 GMT' \
  --no-first-run \
  --no-default-browser-check
