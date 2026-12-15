#!/bin/bash
# Launch wrapper for Google Chrome inside the Selkies session.
set -euo pipefail

# NO RENDERING FLAGS, and that is a decision rather than an omission. The Chromium image
# taught it expensively: --disable-gpu together with --disable-software-rasterizer left the
# browser with NO rasterizer at all, so every page painted blank white on a desktop that
# composited perfectly, and it read as "the browser hangs". Chrome selects a working
# rasterizer by itself. Add nothing here without a measured reason.
#
# --user-data-dir is not a rendering flag: it keeps the profile on the PVC instead of the
# container's ephemeral home, so bookmarks and sign-in survive a pod roll.
exec google-chrome \
  --user-data-dir=/config/.config/google-chrome \
  --no-first-run \
  --no-default-browser-check
