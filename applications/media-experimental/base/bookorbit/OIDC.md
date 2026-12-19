# BookOrbit — Authentik OIDC (operator runbook)

Bibliohazard is the canonical application. It shares the `bookorbit` client and
issuer with this legacy instance. Authentik accepts exactly two callbacks,
`https://bibliohazard.talos00/oauth2-callback` and
`https://bookorbit.talos00/oauth2-callback`. The CronJob described below
targets only the legacy database. Preserve the fork's cluster OIDC provider
when importing local settings.

**TL;DR:** **Fully provisioned from git — no manual step.** The Authentik half is a
native OIDC provider in the shared media blueprint. The BookOrbit half cannot be set
by any manifest (the config lives in BookOrbit's own database), so an hourly CronJob
upserts the provider row directly. **The UI is not the source of truth** — edits in
Settings → OIDC are reverted within the hour.

- BookOrbit **is** a supported Authentik client — upstream lists Authentik as tested
  and working out of the box.
- Callback (already registered in the blueprint): `https://bookorbit.talos00/oauth2-callback`
- The route is already on `websecure`, so this URL works today.
- The pod already carries `catalyst.io/oidc: "true"`, so Kyverno injects the
  `auth.knowledgedump.space` hostAlias before the first token exchange happens.

## Why this is not declarative

There are **no OIDC environment variables** for issuer, client ID, client secret or
redirect URI. From upstream's own `server/.env.example`:

> OIDC config is stored in the database (`app_settings` table, key: `oidc_config`)

The schema is `server/src/db/schema/oidc.ts`, table `oidc_providers`
(`slug`, `issuer_uri`, `client_id`, `client_secret`, `scopes`, `claim_mapping`,
`auto_provision`, …). Multiple providers are supported and discovery is automatic
from `.well-known/openid-configuration`.

The only OIDC *env* vars are runtime tuning — `OIDC_STATE_TTL_SECS`,
`OIDC_DISCOVERY_CACHE_TTL_SECS`, `OIDC_JWKS_CACHE_TTL_SECS`,
`OIDC_CLOCK_TOLERANCE_SECS`, `OIDC_TOKEN_EXCHANGE_TIMEOUT_MS`,
`OIDC_ALLOW_LOCAL_ISSUERS`. None of them configure a provider, so only one is set
— `OIDC_ALLOW_LOCAL_ISSUERS=true`, which is **mandatory here**; see "The SSRF guard"
below.

Consequence: an Authentik blueprint alone would create a provider that nothing
consumes. That is the "half-configured app that appears to work" case, so the
Authentik side was **not** added either — both halves should land together, in one
deliberate pass.

## The SSRF guard — why `OIDC_ALLOW_LOCAL_ISSUERS=true` is mandatory

Symptom when it is missing: the login page says only **"Failed to generate state"**.
Nothing else surfaces it — the Authentik side is healthy, the provider row is correct,
and the discovery URL is reachable from inside the pod. The real error appears only in
the BookOrbit pod log:

```
[auth.oidc_discovery] [fail] issuerUri=https://auth.knowledgedump.space/application/o/bookorbit
  errorClass=PrivateAddressException error="URL resolves to a private or local address"
InternalServerErrorException: Failed to reach OIDC provider
    at OidcDiscoveryService.getDiscoveryDoc (dist/modules/auth/oidc/oidc-discovery.service.js:81)
    at async OidcService.generateState (dist/modules/auth/oidc/oidc.service.js:67)
```

`OidcDiscoveryService` fetches the discovery document and then runs `ensureSafeUrl`
over `token_endpoint`, `jwks_uri`, `userinfo_endpoint` and `end_session_endpoint`. The
guard is armed unless

```js
allowPrivateOidcIssuers = !isProduction || config.app.oidcAllowLocalIssuers === true
```

and `NODE_ENV=production`, so with the flag unset it is always on.

This collides head-on with the Kyverno `oidc-hostalias` mutation, which is doing its
job: it pins `auth.knowledgedump.space` to the in-cluster Traefik ClusterIP
(`10.103.83.240`) precisely so the pod does not hairpin out to the LAN. That address
is RFC1918 — private by definition — so every endpoint in our own discovery document
trips the guard. **The outer fetch succeeds**; it is the post-fetch endpoint validation
that fails, which is why a `wget` of the discovery URL from inside the pod proves
nothing about this failure mode.

The relaxation is narrow. `oidcAllowLocalIssuers` is read by
`oidc-discovery.service.js` and nowhere else — it is the only `allowLocal` /
`allowPrivate` call site under `dist/modules/auth/oidc/` — so it loosens nothing beyond
endpoints that came from our own issuer. The token exchange does not re-apply the guard.

Accepted values are `true` / `1` / `yes` / `on`; anything else fails zod validation at
boot (`booleanEnvFlag`). The var lives in `deployment.yaml`, not here.

Any other app in this cluster that validates issuer endpoints against private ranges
will hit the same wall for the same reason, and will need its own equivalent opt-out.

## What is already done (git-managed)

**Authentik side — DONE.** Mirrors the komga entry in
`infrastructure/base/authentik/media-oidc-blueprint.yaml` (native OIDC, *not* the
`forward_single` proxy providers in `media-experimental-blueprint.yaml` — BookOrbit's
first-party Kobo / KOReader / OPDS clients cannot satisfy a browser cookie challenge,
exactly as for komga):

- `authentik_providers_oauth2.oauth2provider`, `client_type: confidential`,
  `client_id: bookorbit`
- `client_secret: !Env BOOKORBIT_OIDC_CLIENT_SECRET` — **bare `!Env`, no `""` default.**
  A two-arg `!Env [VAR, ""]` mints a *confidential* client with an **empty** secret when
  the var is unset (TALOS-lxz5.5.2 / finding 013); bare `!Env` resolves to null and the
  serializer rejects the entry, so a missing secret fails loudly instead.
- redirect URI `https://bookorbit.talos00/oauth2-callback` (strict)
- `issuer_mode: per_provider` → issuer
  `https://auth.knowledgedump.space/application/o/bookorbit/` (the public-cert host, so
  the pod and any phone both trust it with no homelab-CA plumbing — same rationale as
  the other three)
- `authentik_core.application` (slug `bookorbit`, group `talos-media`,
  `policy_engine_mode: any`) plus the two PolicyBindings (`talos-media`, `cluster-admin`)
- an ESO `Password` generator → Secret `authentik-bookorbit-oidc` in ns `authentik`
  (`infrastructure/base/authentik/externalsecret.yaml`), reflected into
  `media-experimental`. `refreshInterval: "0"` — generate once; a rotation would
  silently break the provider's other half.
- `BOOKORBIT_OIDC_CLIENT_SECRET` on the authentik **worker**
  (`infrastructure/base/authentik/helmrelease.yaml`), `optional: true` so a missing
  secret can never CrashLoop the worker.

The blueprint ConfigMap `authentik-media-oidc-blueprint` was **already** in that
helmrelease's `blueprints.configMaps` list and the file already in
`authentik/kustomization.yaml`, because the komga/kavita/audiobookshelf entries share
them — so adding BookOrbit needed no new mount.

## The app side: `oidc-provisioner.yaml`

Because there is no env var to set (see above), an hourly **CronJob**
(`oidc-provisioner.yaml`) upserts the provider row into BookOrbit's `oidc_providers`
table. It reads the client secret from the reflected `authentik-bookorbit-oidc`
Secret, so both ends of the handshake are the same generated bytes with no manual
coordination.

Settings written declaratively:

| Column | Value |
| --- | --- |
| `slug` | `authentik` |
| `display_name` | `Sign in with Authentik` |
| `enabled` | `true` |
| `issuer_uri` | `https://auth.knowledgedump.space/application/o/bookorbit/` |
| `client_id` | `bookorbit` |
| `client_secret` | from `authentik-bookorbit-oidc` (reflected from ns `authentik`) |
| `scopes` | `openid profile email` |
| `claim_mapping` | `preferred_username` / `name` / `email` / `groups` |
| `auto_provision` | `enabled:true`, `allowLocalLinking:true`, `defaultPermissionNames:[]` |

Three design points worth keeping:

- **CronJob, not Job.** A Job's spec is immutable so Flux could not re-apply an
  edited one; hourly also self-heals UI drift, and it avoids Flux's `wait: true`
  waiting on a TTL'd one-shot Job and stalling the Kustomization.
- **It carries a schema guard.** Writing another app's database couples us to that
  app's schema, and BookOrbit ships roughly weekly. The job asserts every column it
  writes still exists and **exits 1 with an explicit message** on drift, rather than
  silently half-configuring SSO after a column rename.
- **`oidc_providers` is the authoritative table**, verified against the running 2.7.0
  image: `app_settings` also holds a legacy `oidc_config` blob, but
  `dist/modules/auth/oidc/oidc.service.js` resolves providers via
  `oidc-provider.repository.js` → `schema.oidcProviders` (`findBySlug`) and never
  reads that blob.

No restart is needed after a change — the provider row is re-read per login.

To change the config, **edit this file**, not the UI. To force it immediately instead
of waiting for the hour:

```bash
kubectl -n media-experimental create job --from=cronjob/bookorbit-oidc-provisioner \
  bookorbit-oidc-manual
kubectl -n media-experimental logs job/bookorbit-oidc-manual
```

## Two traps — both now git-enforced by the provisioner

These are the two settings that silently break SSO. The provisioner sets both in the
`auto_provision` jsonb column, which is the main advantage of writing the row from
git rather than ticking boxes in a UI. Recorded here because they explain *why*
those values are what they are.

- **Auto-provisioning is OFF by default** (`autoProvision.enabled: false`). Without
  it, a valid Authentik login lands on *"Your account has not been set up"*.
- If any **local BookOrbit accounts already exist** (they do — the setup wizard
  created the first admin), **Allow local account linking** must ALSO be on. It
  matches on the **username claim**. Upstream flags this as a `:::danger:::` — skip
  it and SSO logins create duplicate accounts alongside the local ones instead of
  adopting them. Verified at provisioning time: the authentik username and the
  BookOrbit username are both `Panda`, an exact match, so the existing superuser
  account is adopted rather than duplicated. **A username mismatch is the thing to
  check first** if a new SSO login lands in an unprivileged account.

Group→permission mappings re-sync on every login and *can revoke* permissions;
default permissions are applied once, at account creation.

## Verify (once wired)

```bash
# hostAlias actually injected (this is the bit that silently breaks otherwise)
kubectl -n media-experimental get pod -l app=bookorbit \
  -o jsonpath='{.items[0].spec.hostAliases}'

# Kyverno did NOT skip the mutation
kubectl get policyreport -A -o json | jq -r '.items[] | .metadata.namespace + "/" +
  (.results[]? | select(.policy=="oidc-hostalias" and .result=="fail") | .resources[0].name)'

# discovery reachable from inside the pod
kubectl -n media-experimental exec deploy/bookorbit -- \
  wget -qO- https://auth.knowledgedump.space/application/o/bookorbit/.well-known/openid-configuration
```

---

## Related Issues

<!-- Beads tracking for this doc -->
- EPIC 3 / TALOS-3hl8 — de-pinning media-experimental (BookOrbit is the first
  node-agnostic app in this namespace)
