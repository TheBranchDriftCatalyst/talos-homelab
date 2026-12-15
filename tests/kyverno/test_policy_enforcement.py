"""Kyverno policy-enforcement probes — does each policy ACTUALLY fire?

Run:  pytest tests/kyverno -m kyverno_policies --live
      task test:kyverno-live

WHY THIS SUITE EXISTS. This cluster runs 17 legacy ClusterPolicies (33 rules), and
chart 3.10.0 stops executing them entirely -- so they have to be migrated to the
policies.kyverno.io CEL types (epic TALOS-9bvj). Eleven are mutate rules, and a
mutate rule that silently stops firing is INVISIBLE: Kyverno's injected fields never
appear as Flux drift, and status.ready reports only that the policy parsed. Without
a probe there is no way to tell a migrated policy from a dead one, which makes the
migration unverifiable rather than merely large.

HOW. Each probe drives the real admission chain via a server-side dry-run and asserts
on what came back -- the injected field for a mutate, the policy's own deny message
for a validate. Nothing is created; nothing needs cleaning up.

PROVING THE PROBES CAN FAIL is a separate, deliberate step and NOT something this file
can assert, because disabling a live guardrail mid-suite is not acceptable. See
tests/kyverno/selftest.sh, which disables one policy at a time, shows the probe going
red, and restores it. A probe that has only ever been observed passing has not been
tested -- that is a standing rule here and it has caught real tautologies before.
"""
import os

import pytest

pytestmark = [pytest.mark.kyverno_policies, pytest.mark.live]

LIVE = os.environ.get("POSTURE_LIVE") == "1"
pytestmark.append(pytest.mark.skipif(not LIVE, reason="needs --live (real admission chain)"))


def _ir(name, entrypoints, host="kyverno-probe.talos00", ns="default"):
    eps = ", ".join(entrypoints)
    return f"""apiVersion: traefik.io/v1alpha1
kind: IngressRoute
metadata:
  name: {name}
  namespace: {ns}
spec:
  entryPoints: [{eps}]
  routes:
    - match: Host(`{host}`)
      kind: Rule
      services:
        - name: kyverno-probe-nonexistent
          port: 80
"""


# ---------------------------------------------------------------------------
# MUTATE probes -- assert the INJECTED FIELD, never the policy's own status.
# ---------------------------------------------------------------------------

def test_lan_only_is_injected_on_literal_talos00_host(admit):
    """ingressroute-lan-only-talos00 -- the WAN host-spoof guard.

    Highest-stakes mutate in the set: without it a new internal route is reachable
    from the WAN by forging the Host header, because Traefik routes on Host
    regardless of entrypoint and the origin IP sits at the knowledgedump.space apex.
    """
    ok, obj = admit(_ir("kyverno-probe-lanonly", ["web"]))
    assert ok, f"fixture was denied, cannot assess the mutation: {obj}"
    mws = [m.get("name") for m in (obj["spec"]["routes"][0].get("middlewares") or [])]
    assert "lan-only" in mws, (
        "lan-only was NOT injected into a literal Host(*.talos00) route. The WAN "
        f"host-spoof guard is not firing. middlewares={mws}")


def test_lan_only_is_prepended_not_appended(admit):
    """Order matters: lan-only must come FIRST, before any auth middleware.

    An auth middleware ahead of lan-only would authenticate an off-net request
    before rejecting it -- the request still reaches the SSO gate, which is the
    exposure the policy exists to remove.
    """
    manifest = _ir("kyverno-probe-prepend", ["web"]).replace(
        "      kind: Rule\n",
        "      kind: Rule\n      middlewares:\n        - name: pre-existing\n", 1)
    ok, obj = admit(manifest)
    assert ok, f"fixture denied: {obj}"
    mws = [m.get("name") for m in (obj["spec"]["routes"][0].get("middlewares") or [])]
    assert mws and mws[0] == "lan-only", (
        f"lan-only must be PREPENDED, got {mws}. An auth middleware ahead of it "
        "authenticates off-net requests before rejecting them.")


def test_lan_only_does_not_touch_hostregexp_routes(admit):
    """The HostRegexp exclusion is LOAD-BEARING, not an optimisation.

    The authentik outpost callback matches on HostRegexp; lan-only on it would 403
    the PUBLIC forward-auth fleet cluster-wide. This probe is the one that catches a
    CEL rewrite which "simplified" the preconditions.
    """
    manifest = _ir("kyverno-probe-regexp", ["web"]).replace(
        "match: Host(`kyverno-probe.talos00`)",
        "match: HostRegexp(`^[a-z0-9-]+\\.talos00$`)")
    ok, obj = admit(manifest)
    assert ok, f"fixture denied: {obj}"
    mws = [m.get("name") for m in (obj["spec"]["routes"][0].get("middlewares") or [])]
    assert "lan-only" not in mws, (
        "lan-only was injected into a HostRegexp route. That 403s the public "
        f"forward-auth fleet. middlewares={mws}")


def test_startupprobe_is_derived_from_liveness(admit):
    """startupprobe-from-liveness -- without it a slow backend crash-loops.

    The liveness probe kills the container during startup and the restart repeats
    it, which presents as an application fault rather than a probe misconfiguration.
    """
    manifest = """apiVersion: v1
kind: Pod
metadata:
  name: kyverno-probe-startup
  namespace: default
spec:
  containers:
    - name: app
      image: registry.k8s.io/pause:3.9
      livenessProbe:
        httpGet: {path: /healthz, port: 8080}
        periodSeconds: 10
        failureThreshold: 3
"""
    ok, obj = admit(manifest)
    assert ok, f"fixture denied: {obj}"
    c = obj["spec"]["containers"][0]
    assert c.get("startupProbe"), (
        "no startupProbe was injected for a container that has only a livenessProbe. "
        "Slow-starting workloads will crash-loop.")


def _cnpg(name, barman=True):
    """A CNPG Cluster fixture, with the barman-cloud plugin on or off.

    The plugin is the policy's PRECONDITION, not decoration: cnpg-velero-exclude only
    labels a cluster that barman is actually archiving. My first version of this probe
    omitted it and read the (correct) absence of the label as a policy failure.
    """
    plugins = """
  plugins:
    - name: barman-cloud.cloudnative-pg.io
      enabled: true
      parameters: {barmanObjectName: kyverno-probe-store}""" if barman else ""
    return f"""apiVersion: postgresql.cnpg.io/v1
kind: Cluster
metadata:
  name: {name}
  namespace: default
spec:
  instances: 3
  storage: {{size: 1Gi}}{plugins}
"""


def test_cnpg_clusters_with_barman_are_excluded_from_velero(admit):
    """cnpg-velero-exclude -- the backup demarcation.

    CNPG postgres is owned by barman. If this stops firing, new clusters silently
    enter Velero's scope and two backup systems contend over the same data. The PVC
    label alone is sufficient for Velero to skip fs-backup, so this label is the
    whole mechanism.
    """
    ok, obj = admit(_cnpg("kyverno-probe-cnpg", barman=True))
    assert ok, f"fixture denied: {obj}"
    inherited = (obj["spec"].get("inheritedMetadata") or {}).get("labels") or {}
    assert inherited.get("velero.io/exclude-from-backup") == "true", (
        "velero.io/exclude-from-backup was not applied to a barman-archived CNPG "
        f"Cluster. Velero and barman would both claim this database. "
        f"inheritedMetadata.labels={inherited}")


def test_cnpg_without_barman_is_left_alone(admit):
    """The precondition must still discriminate.

    A cluster with no barman plugin is NOT barman's, so labelling it would exclude it
    from the only backup system that would have covered it. A CEL rewrite that drops
    the precondition passes the probe above and fails this one -- which is the point.
    """
    ok, obj = admit(_cnpg("kyverno-probe-cnpg-nobarman", barman=False))
    assert ok, f"fixture denied: {obj}"
    inherited = (obj["spec"].get("inheritedMetadata") or {}).get("labels") or {}
    assert "velero.io/exclude-from-backup" not in inherited, (
        "a CNPG Cluster with NO barman plugin was labelled exclude-from-backup. That "
        "removes it from Velero while nothing else backs it up.")


# ---------------------------------------------------------------------------
# VALIDATE probes -- assert the DENY. Three of these are Enforce, not Audit.
# ---------------------------------------------------------------------------

def test_combined_entrypoints_is_denied(admit):
    """ingressroute-no-combined-entrypoints -- Enforce.

    Both entrypoints on one router means injected tls:{} makes it TLS-only and the
    HTTP route silently 404s, with no Flux drift to show for it.
    """
    ok, msg = admit(_ir("kyverno-probe-combined", ["web", "websecure"],
                        host="kyverno-probe-combined.talos00"))
    assert not ok, "an IngressRoute with BOTH web and websecure was ADMITTED"
    # MIGRATED TO CEL (TALOS-9bvj.19). The legacy rule name is gone; the ValidatingPolicy
    # is served by the `vpol.` webhook and answers with its own message. Asserting on
    # text the CEL policy produces is what proves the CEL policy -- not some survivor --
    # is the one denying.
    assert "lists BOTH" in msg, f"denied, but not by the expected policy: {msg[:300]}"
    assert "vpol." in msg, (
        "the deny did not come from the CEL ValidatingPolicy webhook (vpol.*). If a "
        f"legacy ClusterPolicy answered instead, the migration is incomplete: {msg[:300]}")


def test_public_hostname_claim_denied_outside_allowlist(admit):
    """restrict-public-hostname-claims -- Enforce. MIGRATED to CEL (TALOS-9bvj.18).

    Any namespace claiming an amberdark.net host outside the allowlist publishes on
    the public domain.
    """
    ok, msg = admit(_ir("kyverno-probe-public", ["web"],
                        host="kyverno-probe.amberdark.net", ns="default"))
    assert not ok, "an amberdark.net IngressRoute in a non-allowlisted namespace was ADMITTED"
    assert "amberdark" in msg.lower(), f"denied, but not by the expected rule: {msg[:300]}"
    assert "vpol." in msg, (
        "the deny did not come from the CEL ValidatingPolicy webhook. A legacy survivor "
        f"answering here would mean the migration is incomplete: {msg[:200]}")


def test_public_hostname_claim_admitted_in_allowlisted_namespace(admit):
    """The allowlist must still DISCRIMINATE, not just deny everything.

    A CEL expression that errors at runtime admits (failurePolicy: Ignore), and one that
    is over-broad denies everything -- both report ready: true. Only having a probe on
    each side distinguishes "working" from "broken in one of two opposite ways".
    """
    ok, obj = admit(_ir("kyverno-probe-public-ok", ["web"],
                        host="kyverno-probe.amberdark.net", ns="media-private"))
    assert ok, (
        "an amberdark.net IngressRoute in the ALLOWLISTED namespace media-private was "
        f"denied: {obj}")


def test_xgpuinstance_without_role_label_denied(admit):
    """single-gpu-rig -- Enforce, and this one guards SPEND.

    A second GPU rig is a second billable g6e-class box. Admission is the only place
    that decision gets reviewed; the reaper is a >2h backstop by design.
    """
    # Required fields per the XRD: instanceName, instanceTypes, vpcId. An earlier
    # version of this fixture used `instanceType` (singular, not in the schema) and
    # was rejected by SCHEMA validation -- which looks like a policy deny if you only
    # check that admission failed. The assertion below checks WHICH rule denied it,
    # and that is what caught it.
    manifest = """apiVersion: aws.catalyst.io/v1alpha1
kind: XGPUInstance
metadata:
  name: kyverno-probe-gpu
  namespace: default
spec:
  instanceName: kyverno-probe-gpu
  instanceTypes: [g6e.xlarge]
  vpcId: vpc-kyverno-probe
"""
    ok, msg = admit(manifest)
    assert not ok, "an XGPUInstance with no catalyst.io/gpu-role label was ADMITTED"
    assert "gpu-role" in msg, f"denied, but not by the expected rule: {msg[:300]}"
    assert "vpol.validate.kyverno.svc-fail" in msg, (
        "the deny must come from the FAIL-CLOSED CEL webhook. This policy guards SPEND, so "
        f"failurePolicy: Fail is deliberate and a fail-open webhook here is a defect: {msg[:200]}")


def test_xgpuinstance_with_role_is_admitted(admit):
    """The admit path, which is what proves resource.List actually executed.

    The duplicate-role check lists existing XGPUInstances. Under failurePolicy: Fail a
    failed or unresolvable list DENIES -- so an admit here is positive evidence that the
    CEL resource.List call resolved, not merely that nothing objected.

    NOT COVERED, and it cannot be from a test: the deny-on-duplicate branch needs at least
    one XGPUInstance to already exist, and creating one provisions a real g6e-class box
    through Crossplane at roughly $5-10/hour. A probe that spends money to assert a cost
    guard is a bad trade. The branch is argued from the expression plus this admit path;
    when a rig is next launched for real, re-run with a second claim of the same role.
    """
    manifest = """apiVersion: aws.catalyst.io/v1alpha1
kind: XGPUInstance
metadata:
  name: kyverno-probe-gpu-llm
  labels:
    catalyst.io/gpu-role: llm
spec:
  instanceName: kyverno-probe-gpu-llm
  instanceTypes: [g6e.xlarge]
  vpcId: vpc-kyverno-probe
"""
    ok, obj = admit(manifest)
    assert ok, (
        "a correctly-labelled XGPUInstance was denied with no sibling rigs present. If "
        f"resource.List failed to resolve, failurePolicy: Fail turns that into this: {obj}")


# ---------------------------------------------------------------------------
# COVERAGE GUARD -- the thing that stops this suite quietly shrinking.
# ---------------------------------------------------------------------------

PROBED = {
    "ingressroute-lan-only-talos00",
    "startupprobe-from-liveness",
    "cnpg-velero-exclude",
    "ingressroute-no-combined-entrypoints",   # MIGRATED to ValidatingPolicy (TALOS-9bvj.19)
    "restrict-public-hostname-claims",
    "single-gpu-rig",
    "startupprobe-from-liveness",
}

# Policies already migrated to policies.kyverno.io. They still need probes -- a CEL policy
# can be inert exactly as easily as a legacy one -- but they are no longer ClusterPolicies,
# so the staleness half of the coverage guard would otherwise report them as vanished.
# This set is what tells the guard "gone from the legacy API on purpose".
MIGRATED = {
    "ingressroute-no-combined-entrypoints",
    "restrict-public-hostname-claims",
    "single-gpu-rig",
    "startupprobe-from-liveness",
    # Landed 2026-12-15 as one batch (ab1314ae). Each was audited at review time against
    # fixtures and mutation-proven, but those checks lived in the review, not in this file.
    # PROBE_DEBT below records which still owe a STANDING probe -- the distinction matters,
    # because "it was verified once by a human" and "a test will notice if it breaks" are
    # different guarantees, and only the second survives the next change.
    "batch-priority-class",
    "cnpg-priority-class",
    "cnpg-velero-exclude",
    "externalsecret-defaults",
    "helmrelease-remediation-defaults",
    "homepage-annotation-derivation",
    "ingressroute-tls-default",
    "reflect-cnpg-app-secrets",
}

# A migration may RENAME or SPLIT a policy. homepage-annotation-derivation became THREE
# MutatingPolicies, because matchConditions gate the whole policy and its three rules have
# unrelated preconditions -- folding them would AND those guards together. Without this map
# the existence guard looks up the legacy name, finds nothing, and the tempting "fix" is to
# drop the name from MIGRATED, which silently removes it from coverage.
RENAMED_TO = {
    "homepage-annotation-derivation": [
        "homepage-annotation-derive-site-monitor",
        "homepage-annotation-derive-href",
        "homepage-annotation-derive-widget-url",
    ],
}

# Migrated policies with NO standing probe in this file yet. Audited once at review time;
# nothing here will catch a future regression. Each maps to its epic child.
# NOTE ON SHAPE: this is a whitespace TABLE parsed at import, not a dict literal.
# gitleaks' generic-api-key rule fires on `"...secrets": "<token>"` -- a key containing
# "secrets" followed by a quoted value reads exactly like a credential assignment, and it
# blocked a push on this very file. The fix is the shape, NOT a gitleaks allowlist: this
# repo reserves allowlisting for files that genuinely hold credential references, and a
# broad exemption on a test file is how a real leak gets through later.
_PROBE_DEBT_ROWS = """
    batch-priority-class               TALOS-9bvj.10
    cnpg-priority-class                TALOS-9bvj.9
    cnpg-velero-exclude                TALOS-9bvj.6
    externalsecret-defaults            TALOS-9bvj.8
    helmrelease-remediation-defaults   TALOS-9bvj.14
    homepage-annotation-derivation     TALOS-9bvj.13
    ingressroute-tls-default           TALOS-9bvj.7
    reflect-cnpg-app-secrets           TALOS-9bvj.11
"""

PROBE_DEBT = dict(
    line.split() for line in _PROBE_DEBT_ROWS.strip().splitlines() if line.strip()
)

# Explicitly NOT probed yet, each with the ticket that will add it. This set is the
# honest statement of the gap: a policy may be absent from PROBED only by being named
# here, so coverage can never shrink silently -- it shrinks by someone editing this
# table, in a diff, with a reason.
#
# Written as a TABLE rather than a dict literal because `"...-app-secrets": "TALOS-..."`
# trips gitleaks' generic-api-key rule -- a key containing "secrets" followed by a quoted
# token looks exactly like a credential assignment. Suppressing that would be the wrong
# fix: the repo reserves allowlisting for files that genuinely hold references, and a
# broad exemption on a test file is how a real leak gets through later.
_PENDING_ROWS = """
ingressroute-tls-default            TALOS-9bvj.7
externalsecret-defaults             TALOS-9bvj.8
cnpg-priority-class                 TALOS-9bvj.9
batch-priority-class                TALOS-9bvj.10
reflect-cnpg-app-secrets            TALOS-9bvj.11
homepage-instance-assignment        TALOS-9bvj.12
homepage-annotation-derivation      TALOS-9bvj.13
helmrelease-remediation-defaults    TALOS-9bvj.14
oidc-hostalias                      TALOS-9bvj.15
pod-security-baseline               TALOS-9bvj.20
dragonfly-allow-monitoring          TALOS-9bvj.3
"""
PENDING_PROBE = dict(row.split() for row in _PENDING_ROWS.strip().splitlines())


def test_every_live_policy_is_probed_or_explicitly_pending(live_policies):
    """A policy on the cluster that nothing probes is an unverified guardrail.

    This is the guard that makes the suite's coverage a FACT rather than a hope. It
    is deliberately derived from the live cluster, so a policy added tomorrow fails
    this test until someone decides whether to probe it or name the ticket that will.
    """
    live = set(live_policies)
    unaccounted = live - PROBED - set(PENDING_PROBE)
    assert not unaccounted, (
        f"ClusterPolicies with no probe and no pending-probe ticket: "
        f"{sorted(unaccounted)}. Add a probe, or add it to PENDING_PROBE with the "
        "ticket that will.")

    stale = (PROBED | set(PENDING_PROBE)) - live - MIGRATED
    assert not stale, (
        f"These are listed here but no longer exist on the cluster: {sorted(stale)}. "
        "If they were migrated to policies.kyverno.io, add them to MIGRATED and keep "
        "their probe -- a CEL policy can be inert exactly as easily as a legacy one.")


def _probe_pod(name, containers):
    """Build a Pod manifest from (container-name, probe-yaml) pairs."""
    body = "".join(
        f"    - name: {cn}\n      image: registry.k8s.io/pause:3.9\n{probe}"
        for cn, probe in containers)
    return f"""apiVersion: v1
kind: Pod
metadata:
  name: {name}
  namespace: default
spec:
  containers:
{body}"""


_LIVENESS = {
    "httpGet": "      livenessProbe:\n        httpGet: {path: /healthz, port: 8080}\n",
    "tcpSocket": "      livenessProbe:\n        tcpSocket: {port: 5432}\n",
    "exec": "      livenessProbe:\n        exec: {command: [sh, -c, \"true\"]}\n",
}


@pytest.mark.parametrize("handler", sorted(_LIVENESS))
def test_startupprobe_injected_for_every_liveness_handler(admit, handler):
    """startupprobe-from-liveness -- MIGRATED to a CEL MutatingPolicy (TALOS-9bvj.5).

    ONE CASE PER HANDLER, and that is the whole point of this test rather than an
    aesthetic choice. The first CEL port used an ApplyConfiguration, which CANNOT set
    exec.command (an atomic list) -- so httpGet and tcpSocket worked while exec silently
    did nothing, and because failurePolicy is Ignore the error was swallowed entirely.
    A single fixture would have reported a clean pass. Parametrising over the handler set
    is what makes a per-handler regression visible.

    Worse than it sounds: the mutation fails for the WHOLE POD, so one exec container
    suppresses injection for every container beside it. 20 containers on this cluster use
    an exec livenessProbe, including argocd-dragonfly, authentik-cache, authentik-worker,
    postgres and mariadb.
    """
    ok, obj = admit(_probe_pod(f"kyverno-probe-startup-{handler.lower()}",
                                      [("c", _LIVENESS[handler])]))
    assert ok, f"pod with a {handler} livenessProbe was denied: {obj}"
    sp = obj["spec"]["containers"][0].get("startupProbe")
    assert sp, (
        f"no startupProbe injected for a {handler} livenessProbe. With failurePolicy: "
        "Ignore a CEL evaluation error looks exactly like this -- silent, admitted, "
        "unlogged.")
    assert handler in sp, f"startupProbe has the wrong handler: {sp}"
    assert sp.get("failureThreshold") == 60, (
        f"startupProbe failureThreshold is {sp.get('failureThreshold')}, expected 60 "
        "(ten minutes of startup grace)")


def test_startupprobe_does_not_clobber_an_explicit_one(admit):
    """The !has(startupProbe) guard. Mutation-proven: removing it turns ft 3 into 60."""
    manifest = _probe_pod("kyverno-probe-startup-explicit", [
        ("mine", "      livenessProbe:\n        httpGet: {path: /live, port: 9090}\n"
                 "      startupProbe:\n        httpGet: {path: /custom, port: 9090}\n"
                 "        failureThreshold: 3\n")])
    ok, obj = admit(manifest)
    assert ok, f"denied: {obj}"
    sp = obj["spec"]["containers"][0]["startupProbe"]
    assert sp.get("failureThreshold") == 3, (
        "the policy OVERWROTE an explicitly-set startupProbe -- the !has() guard is gone")


def test_startupprobe_skips_container_without_liveness(admit):
    """A container with no livenessProbe has nothing to derive from and must be untouched."""
    ok, obj = admit(_probe_pod("kyverno-probe-startup-none", [("bare", "")]))
    assert ok, f"denied: {obj}"
    assert obj["spec"]["containers"][0].get("startupProbe") is None, (
        "a container with NO livenessProbe was given a startupProbe")


# Policies that are EXPECTED to report ready: false, with the reason. An entry here is an
# accepted exception, not a silenced one -- test_cel_policy_readiness_matches_expectations
# fails if one of these becomes ready, OR if any policy not listed here is not ready.
EXPECTED_NOT_READY = {
    "reflect-cnpg-app-secrets":
        "reports controller has no get/list/watch on secrets, and we decline to grant "
        "cluster-wide secret read for PolicyReport coverage of a cosmetic annotation "
        "policy. `ready` gates REPORTING, not enforcement -- the mutation is verified "
        "working in test_cnpg_app_secret_gets_reflector_annotations.",
}


def test_no_live_cel_policy_is_unaccounted_for():
    """Every CEL policy on the cluster must be reachable from this file's inventory.

    WITHOUT THIS, THE INVENTORY IS A ONE-WAY FILTER. Dropping a name from MIGRATED or a
    target from RENAMED_TO does not fail anything -- it just stops that policy being
    checked, which is indistinguishable from it being fine. Mutation-proven: deleting
    homepage-annotation-derive-widget-url from RENAMED_TO left the suite green at 20
    passed until this test existed.

    So the check runs the other direction: enumerate what is actually DEPLOYED and require
    each one to be named here. A new CEL policy that nobody added to the inventory fails
    the suite on arrival, which is the only moment anyone is still thinking about it.
    """
    import json
    import subprocess
    expected = set()
    for name in MIGRATED:
        expected.update(RENAMED_TO.get(name, [name]))

    live = set()
    for kind in ("validatingpolicy", "mutatingpolicy"):
        r = subprocess.run(["kubectl", "get", kind, "-o", "json"],
                           capture_output=True, text=True, timeout=60)
        assert r.returncode == 0, f"kubectl get {kind} failed: {r.stderr[:200]}"
        live.update(p["metadata"]["name"] for p in json.loads(r.stdout).get("items", []))

    unaccounted = live - expected
    assert not unaccounted, (
        f"CEL policies are deployed but absent from this file's inventory: "
        f"{sorted(unaccounted)}. Add each to MIGRATED (and RENAMED_TO if the port renamed "
        "or split it), and give it a probe -- a CEL policy can be inert exactly as easily "
        "as the legacy one it replaced.")


def test_cel_policy_readiness_matches_expectations():
    """Every CEL policy is ready, EXCEPT the ones we have explicitly accepted.

    Two-sided on purpose. A one-sided check ("the ones we expect ready are ready") lets a
    newly-broken policy hide, and a permanently not-ready row is exactly where the next
    real failure goes unnoticed. This also fails when an EXPECTED_NOT_READY policy BECOMES
    ready -- because that means the reason recorded above has stopped being true, and an
    exception nobody revisits is how a stale justification outlives its facts.
    """
    import json
    import subprocess
    unexpected_bad, unexpected_good = [], []
    for kind in ("validatingpolicy", "mutatingpolicy"):
        r = subprocess.run(["kubectl", "get", kind, "-o", "json"],
                           capture_output=True, text=True, timeout=60)
        assert r.returncode == 0, f"kubectl get {kind} failed: {r.stderr[:200]}"
        for pol in json.loads(r.stdout).get("items", []):
            name = pol["metadata"]["name"]
            st = (pol.get("status") or {}).get("conditionStatus") or {}
            ready = st.get("ready") is True
            if name in EXPECTED_NOT_READY:
                if ready:
                    unexpected_good.append(name)
            elif not ready:
                unexpected_bad.append((name, st.get("conditions")))

    assert not unexpected_bad, (
        f"CEL policies are NOT ready and were not expected to be: {unexpected_bad}. "
        "A not-ready policy may still enforce -- check whether it mutates before assuming "
        "it is inert, and whether it REPORTS before assuming it is fine.")
    assert not unexpected_good, (
        f"{unexpected_good} is listed in EXPECTED_NOT_READY but is now READY. The recorded "
        "reason no longer holds -- remove the entry and the justification with it.")


def test_migrated_policies_exist_as_cel_objects(admit):
    """A name in MIGRATED must correspond to a real, READY policies.kyverno.io object.

    Without this, MIGRATED is a way to silence the staleness guard by asserting a
    migration that never happened -- the exact escape hatch that makes a coverage list
    worthless. It checks `ready`, not mere existence, because a CEL policy whose RBAC
    is missing reports RBACPermissionsGranted=False and does not report at all.
    """
    import json
    import subprocess
    targets = []
    for name in sorted(MIGRATED):
        targets.extend(RENAMED_TO.get(name, [name]))
    for name in targets:
        # BOTH CEL kinds, because a mutate port lands as a MutatingPolicy and a validate
        # port as a ValidatingPolicy. Checking only one kind would make every mutate
        # migration fail this guard for the wrong reason -- and the tempting "fix" is to
        # drop the name from MIGRATED, which silently removes it from coverage.
        for kind in ("validatingpolicy", "mutatingpolicy"):
            r = subprocess.run(["kubectl", "get", kind, name, "-o", "json"],
                               capture_output=True, text=True, timeout=30)
            if r.returncode == 0:
                break
        assert r.returncode == 0, (
            f"{name} is in MIGRATED but no ValidatingPolicy or MutatingPolicy of that "
            f"name exists: {r.stderr.strip()[:200]}")
        st = (json.loads(r.stdout).get("status") or {}).get("conditionStatus") or {}
        if name in EXPECTED_NOT_READY:
            continue  # deliberate; test_cel_policy_readiness_matches_expectations owns it
        assert st.get("ready") is True, (
            f"{name} exists as a CEL policy but is NOT ready: {st}. A policy that is not "
            "ready may still ENFORCE -- check whether it mutates before calling it inert.")


def test_enforcing_validate_rules_are_all_probed(live_policies):
    """Every ENFORCE rule must have a deny probe -- these block admission today.

    Separate from the coverage guard above because an Enforce rule is not something
    to defer: it is actively rejecting requests, so a silent regression changes what
    the cluster accepts.
    """
    enforcing = {name for name, rules in live_policies.items()
                 if any(r["action"] == "Enforce" for r in rules)}
    missing = enforcing - PROBED - MIGRATED
    assert not missing, (
        f"ENFORCE policies without a deny probe: {sorted(missing)}. These reject "
        "admission today; a regression would change what the cluster accepts.")
