# Self-hosted Chrome extension distribution

## TL;DR

Chrome will not let you install an extension from a file any more. The only way to
ship one to your own machines without publishing to the Web Store is an
**enterprise policy pointing at a self-hosted update manifest**.

- Sign a CRX with a persistent key -> stable extension ID
- Serve `utarr.crx` + `updates.xml` from the cluster as `application/x-chrome-extension`
- Add one `ExtensionSettings` entry per machine, pointing at the **XML**, with
  `override_update_url: true` so the host stays policy-configurable
- Chrome then installs it, auto-updates it, and shows no developer-mode nag

Worked example: `utarr`, an applet in `@catalyst-swiss-army-knife`.
Host: `applications/downloads/utarr-dist/` -> `https://utarr-dist.talos00`.

## Why this shape

Three dead ends, so nobody re-tries them:

| Approach | Why it does not work |
|---|---|
| Drag a `.crx` onto `chrome://extensions` | Chrome removed this years ago |
| `--load-extension=<dir>` | **Google Chrome Stable refuses it** — `--load-extension is not allowed in Google Chrome, ignoring`. Chromium still accepts it, which is why dev/verification uses Chromium |
| Self-host a CRX with only `update_url` in the manifest | Chrome ignores updates from non-Web-Store hosts unless policy allows the source |

What remains is enterprise policy. It is well supported and needs no Google account.

## The pieces

### 1. A persistent signing key -> a stable ID

```bash
openssl genrsa 2048 | openssl pkcs8 -topk8 -nocrypt -out utarr.pem
chmod 600 utarr.pem
```

The extension ID is derived from the public key, and the policy references that ID.
If the key changes, the ID changes and **every installed policy silently stops
matching**. So the public half is pinned into `manifest.json` as `key`, which makes
the ID stable across rebuilds and machines.

```bash
# public key for manifest.json "key"
openssl rsa -in utarr.pem -pubout -outform DER | base64 | tr -d '\n'

# the extension ID — note 16, NOT 32
openssl rsa -in utarr.pem -pubout -outform DER \
  | openssl dgst -sha256 -binary | head -c 16 | xxd -p -c 16 | tr '0-9a-f' 'a-p'
```

> **`head -c 16`.** The ID is the first **16 bytes** of the digest, hex-expanded to 32
> characters and mapped `0-9a-f` -> `a-p`. Taking 32 bytes yields a 64-character string
> that is not a valid extension ID. This was wrong in the first draft of the utarr plan
> and produced a bogus ID until it was caught.

---

> 🔑 **`utarr.pem` is a secret and is gitignored (`*.pem`).** It is backed up as a
> 1Password document in vault `catalyst-eso` — retrieve with
> `op document get 'utarr extension signing key (rotated 2026-10-30)' --vault catalyst-eso --output utarr.pem`
> (then `chmod 600`). Verify any restore by checksum, never by printing it: an earlier
> rotation here was forced precisely because two lines of key material were echoed to a
> terminal while debugging. Lose it and every
> policy-installed browser needs reinstalling under a new ID. Leak it and someone can
> sign a counterfeit update your machines will accept. Back it up outside the repo —
> 1Password, alongside the app's other credentials.

### 2. The update manifest

```xml
<?xml version='1.0' encoding='UTF-8'?>
<gupdate xmlns='http://www.google.com/update2/response' protocol='2.0'>
  <app appid='mngmmkjkalahaifjgffmgnljjjpeienh'>
    <updatecheck codebase='https://utarr-dist.talos00/utarr.crx' version='1.0.0' />
  </app>
</gupdate>
```

`version` must match `manifest.json`'s version — that comparison is what triggers an
update. `manifest.json` also carries `"update_url"` pointing back at this file.

### 3. The host

A one-pod nginx serving a PVC, behind Traefik.

The hostname needs an **exact SAN** on the cert. The wildcard is not enough: a
single-label parent makes `*.talos00` invalid on Apple platforms, so Chrome there
rejects a cert that only matches by wildcard no matter how the CA is trusted. The
hourly SAN CronJob derives the exact entry, so a route created between runs is
un-installable until it fires — check for the SAN, do not assume the wildcard covers you.

```nginx
# default_type per-location, NOT a server-level `types { ... }` block: a types
# block REPLACES the mime map inherited from nginx.conf instead of extending
# it, which silently serves updates.xml as octet-stream too.
location ~ \.crx$ {
  default_type application/x-chrome-extension;
}
```

> ⚠️ **The MIME type is the whole thing.** Serving `.crx` as
> `application/octet-stream` makes the install fail with no useful error. If an install
> mysteriously does nothing, check `curl -I` for the content type first.

Two more constraints:

- **No Authentik on this route.** Chrome fetches updates headlessly and cannot complete
  an SSO redirect. `lan-only` is the access control instead.
- **`nginx-unprivileged` on :8080.** The `downloads` namespace enforces restricted
  PodSecurity and stock nginx binds :80 as root.

## Release process

```bash
cd ~/catalyst-devspace/workspace/@catalyst-swiss-army-knife

task package     # build + release/utarr-<version>.zip
task release     # + release/utarr.crx and release/updates.xml, signed with utarr.pem
```

`task release` reads the version from `manifest.json` (not `package.json` — the manifest
version is what Chrome compares), derives the ID from the key, packs the CRX, and
regenerates `updates.xml`.

**To publish**, copy both files into the host's PVC — the NFS share is
`192.168.1.36:/volume1/appdata/downloads/utarr-dist`:

```bash
POD=$(kubectl get pod -n downloads -l app=utarr-dist -o jsonpath='{.items[0].metadata.name}')
kubectl cp release/utarr.crx   downloads/$POD:/usr/share/nginx/html/utarr.crx
kubectl cp release/updates.xml downloads/$POD:/usr/share/nginx/html/updates.xml
```

(If the Synology share is mounted locally, copy straight to it instead.)

**Verify the MIME type before trusting the install:**

Never verify this with `curl -k`. `-k` skips certificate validation, which is
precisely what Chrome will not skip — a `-k` check passes against a cert Chrome
refuses. Verify against the homelab CA instead, so the check covers the chain and
the hostname:

```bash
# Homebrew curl carries its OWN CA bundle and ignores the macOS keychain, so a
# bare curl fails with rc=60 even when Chrome is perfectly happy. Pass the CA.
security find-certificate -a -c homelab-ca -p \
  /Library/Keychains/System.keychain > /tmp/homelab-ca.pem

curl -sI --cacert /tmp/homelab-ca.pem \
  --resolve utarr-dist.talos00:443:192.168.1.54 \
  -w 'ssl_verify=%{ssl_verify_result}\n' \
  https://utarr-dist.talos00/utarr.crx | grep -iE 'content-type|ssl_verify'
# expect: application/x-chrome-extension  AND  ssl_verify=0
```

To confirm the exact SAN is present at all:

```bash
echo | openssl s_client -connect 192.168.1.54:443 \
  -servername utarr-dist.talos00 2>/dev/null \
  | openssl x509 -noout -ext subjectAltName | grep -o 'DNS:utarr-dist.talos00'
```

### Shipping an update

1. Bump `version` in `manifest.json`
2. `task release`
3. Copy both files up again
4. `chrome://extensions` -> **Update**, or wait for Chrome's own poll

Chrome compares `updates.xml`'s `version` against the installed one. Forgetting the bump
means nothing happens, silently.

## Installing on a machine (macOS, one-time, needs sudo)

```bash
sudo plutil -replace ExtensionSettings -json '{
  "mngmmkjkalahaifjgffmgnljjjpeienh": {
    "installation_mode": "force_installed",
    "update_url": "https://utarr-dist.talos00/updates.xml",
    "override_update_url": true
  }
}' /Library/Preferences/com.google.Chrome.plist
```

> The policy's `update_url` points at the **XML, not the CRX**. Pointing it at the
> `.crx` is a common mistake and fails silently.

### Why `override_update_url: true`

Chrome's updater reads `update_url` from the **signed** manifest, so no in-extension
setting can ever reach it — and that immutability is deliberate: an extension able to
rewrite its own update URL at runtime would be a supply-chain attack primitive.

By default the policy URL is used for the *initial install only*; every later update
check falls back to the manifest's baked-in `update_url`. That means moving the dist
host would require a rebuild, a version bump and a re-release to walk existing clients
across. `override_update_url: true` makes the policy URL authoritative for updates
too, which moves the host out of the signed artifact and into machine policy — so
changing hosts (e.g. `.talos00` -> a publicly-trusted `knowledgedump.space` name)
becomes a one-line policy edit with no release at all.

### Use `plutil -replace -json`, never `defaults write`

`ExtensionSettings` is a dictionary of dictionaries containing a real boolean.
`defaults write ... -dict-add` with an old-style plist stores that boolean as the
**string** `"true"`, which is not what Chrome's policy parser wants: the override then
silently does nothing and Chrome quietly keeps using the manifest URL — a failure with
no error anywhere. Measured with `plutil -p`:

| form | stored as |
|---|---|
| `plutil -replace -json` | `"override_update_url" => true` |
| `defaults write -dict-add` | `"override_update_url" => "true"` |

`ExtensionInstallSources` is NOT required for this path. It gates *user-initiated*
installs from off-store URLs, and a `force_installed` extension does not use that
path. Add it only to also allow dragging the `.crx` in by hand.

Quit Chrome fully, reopen, and check `chrome://policy` — ExtensionSettings should show
OK. Then `chrome://extensions` should list the extension as managed by policy, with no
"Disable developer mode extensions" bubble.

Debug order when it does not appear:

1. **The cert first** — no exact SAN for the host means Chrome never gets as far as
   reading the manifest, and every later check looks fine. Verify with the openssl
   command above, never with `curl -k`.
2. `chrome://policy` — policy missing means the plist did not take; policy present
   but `override_update_url` showing as a string means `defaults write` was used
   instead of `plutil -replace -json`
3. policy present but no extension — the update XML or the MIME type is wrong
4. extension present but stale — version in `updates.xml` was not bumped

**Cost of this approach:** policy install is per-machine and needs sudo, so it is not
push-button across devices. That is the trade for not publishing.

**But "there is no MDM here" is false, and it matters.** `teakbookM5DJ` is managed by
Addigy — which is why `~/.dotfiles` deliberately does *not* install Chrome there (the MDM
deploys it root-owned and brew cannot sudo during activation). On an MDM-managed machine
`/Library/Managed Preferences/` belongs to the MDM and **outranks** the
`/Library/Preferences/` plist this pattern writes, so a locally-set policy can be silently
overridden. Force-installing a personal extension on a work-managed Mac is also a policy
question before a technical one. Treat MDM hosts as out of scope unless that is settled
deliberately. Provisioning work is tracked in `TALOS-tflv`.

## Local development

Do **not** use `task dev` to verify anything network-facing: it passes
`--disable-web-security`, which masks cross-origin failures that will happen in a real
browser. Use `task chrome:strict`, which launches Chromium (not Chrome Stable, which
refuses `--load-extension`) without that flag.

---

## Related Issues

<!-- Beads tracking for this doc -->
