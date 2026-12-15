# Google Chrome (the real thing) on the linuxserver Selkies base.
#
# WHY THIS EXISTS: CHROMIUM CANNOT SIGN IN TO A GOOGLE ACCOUNT, EVER.
# Browser sign-in needs OAuth client credentials compiled into the binary, and Google's
# terms forbid redistributing those in a public build -- so every distro Chromium, and
# linuxserver/chromium with it, ships WITHOUT them and the feature is simply absent. It is
# not a setting, a flag, or a profile problem; no configuration reaches it.
#   https://www.chromium.org/developers/how-tos/api-keys/
#
# This mattered here because the Kasm image we migrated away from shipped REAL CHROME, so
# sign-in worked before and silently stopped afterwards. Logging into Gmail as a WEBSITE
# still works in Chromium -- it is browser sign-in and sync that are gone, which is why the
# symptom read as "it hangs and never adds my account".
#
# Google ships Chrome as a Debian package with its own keys baked in, so installing it on
# the same Selkies base restores sign-in while keeping audio, clipboard, webcam and the
# WebRTC display identical to the Chromium image.
FROM lscr.io/linuxserver/baseimage-selkies:debiantrixie

ARG CHROME_CHANNEL=stable

RUN set -eux; \
    apt-get update; \
    apt-get install --no-install-recommends -y ca-certificates curl gnupg; \
    curl -fsSL https://dl.google.com/linux/linux_signing_key.pub \
      | gpg --dearmor -o /usr/share/keyrings/google-chrome.gpg; \
    echo "deb [arch=amd64 signed-by=/usr/share/keyrings/google-chrome.gpg] https://dl.google.com/linux/chrome/deb/ stable main" \
      > /etc/apt/sources.list.d/google-chrome.list; \
    apt-get update; \
    apt-get install --no-install-recommends -y "google-chrome-${CHROME_CHANNEL}"; \
    apt-get clean; \
    rm -rf /var/lib/apt/lists/* /tmp/* /var/tmp/*

# Google's package installs a daily cron job and re-adds its own apt source so Chrome
# updates itself out from under the image. Both are removed so the IMAGE TAG is the only
# thing that moves the browser version -- otherwise a digest-pinned deployment drifts
# silently, which is the opposite of what pinning is for.
RUN rm -f /etc/cron.daily/google-chrome /etc/apt/sources.list.d/google-chrome.list

COPY --chmod=755 start-chrome.sh /usr/local/bin/start-chrome.sh
RUN mkdir -p /defaults && \
    printf '%s\n' '#!/bin/bash' 'exec /usr/local/bin/start-chrome.sh' > /defaults/autostart && \
    chmod +x /defaults/autostart

ENV TITLE="Secure Chrome"
