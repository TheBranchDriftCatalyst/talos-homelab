"""Live acceptance. Requires --live and a reconciled cluster.

Asserts the ABSENCES that matter, against the running API rather than the YAML -- the
repo's dominant defect class is a change that is real in a manifest and absent from the
thing that runs.

The three bare-API tests here assume a smoke claim (CLAIM, in NS) has already been
applied and reconciled by hand -- see the companion manual steps in task-7-report.md.
That is deliberate: the load-bearing proof for this task is a human watching a PVC
survive a claim deletion, not a fixture that creates and tears down state no operator
ever exercises.

The CEL-rejection cases are the exception: they are fully self-contained
(kubectl apply --dry-run=server never persists anything) and exercise all five
combinations of clientAuth.mode x clients, because the offline suite can only assert
substrings of the CEL rule text -- it cannot execute CEL. The live API server is the
only place these rules actually run, so this is the only place an operator inversion
(!= -> ==, || -> &&) would ever be caught.
"""
import json
import os
import subprocess

import pytest

pytestmark = [pytest.mark.integration, pytest.mark.live]

NS = "tor-onion"
CLAIM = "onion-smoke"

# Syntactically valid per the XRD pattern ^descriptor:x25519:[A-Z2-7]{52}$ -- never has to
# decode to a real key, the CEL rules and the CRD schema only ever check the shape.
_DUMMY_PUBKEY = "descriptor:x25519:ABCDEFGHIJKLMNOPQRSTUVWXYZ234567ABCDEFGHIJKLMNOPQRST"


@pytest.fixture(autouse=True)
def _require_live():
    # POSTURE_LIVE, not the `live` fixture: that fixture is defined in tests/conftest.py,
    # and pytest scopes conftest fixtures by directory, so a suite co-located under
    # infrastructure/base/ cannot see it -- "fixture not found" even when --live is
    # passed. conftest.py propagates this env flag for exactly that case. The
    # pytest.mark.live marker alone is a label for `pytest -m live` selection; it does
    # not skip anything by itself, so every test here must self-skip without it.
    if os.environ.get("POSTURE_LIVE") != "1":
        pytest.skip("requires --live")


def _kubectl(*args):
    return subprocess.run(["kubectl", *args], capture_output=True, text=True, timeout=60).stdout


def _kubectl_run(*args, input_=None):
    """Like _kubectl but returns the full CompletedProcess -- callers need the exit code,
    not just stdout, to tell ADMITTED from REJECTED."""
    return subprocess.run(["kubectl", *args], input=input_, capture_output=True, text=True, timeout=60)


def test_xrd_is_established():
    out = _kubectl("get", "xrd", "catalystonionapps.net.catalyst.io", "-o", "json")
    conds = {c["type"]: c["status"] for c in json.loads(out)["status"]["conditions"]}
    assert conds.get("Established") == "True"


def _composed_manifest_label(obj):
    """The catalyst.io/composition label lives on the EMBEDDED manifest
    (spec.forProvider.manifest.metadata.labels) -- composition.yaml puts it there, on the
    rendered ConfigMap/Deployment/NetworkPolicy, not on the wrapping Object CR's own
    metadata. The wrapping Object only ever carries crossplane.io/composite. Checking
    o["metadata"]["labels"] instead (as a first draft of this file did) silently matches
    zero objects on every claim, which makes both assertions below pass vacuously -- the
    exact "real in the manifest, absent from what runs" failure mode this suite exists
    to catch, this time in the test itself."""
    return obj["spec"]["forProvider"]["manifest"].get("metadata", {}).get("labels", {}).get("catalyst.io/composition")


def test_claim_emits_exactly_four_objects():
    out = _kubectl("get", "objects.kubernetes.m.crossplane.io", "-A", "-o", "json")
    mine = [o for o in json.loads(out)["items"] if _composed_manifest_label(o) == "catalyst-onion-app"]
    kinds = sorted(o["spec"]["forProvider"]["manifest"]["kind"] for o in mine)
    assert kinds == ["ConfigMap", "ConfigMap", "Deployment", "NetworkPolicy"]


def test_composite_owns_no_pvc_and_no_namespace():
    """The decision the whole design rests on, checked against the live API."""
    out = _kubectl("get", "objects.kubernetes.m.crossplane.io", "-A", "-o", "json")
    kinds = {o["spec"]["forProvider"]["manifest"]["kind"] for o in json.loads(out)["items"]
             if _composed_manifest_label(o) == "catalyst-onion-app"}
    assert "PersistentVolumeClaim" not in kinds
    assert "Namespace" not in kinds
    assert kinds, "no composed objects found at all -- the label lookup itself is broken, not just empty"


def _manifest(name, client_auth):
    """A throwaway CatalystOnionApp varying only spec.clientAuth. backend/identity/vpn are
    syntactically valid but never dereferenced -- --dry-run=server validates the object
    against the schema + CEL and never reconciles it."""
    lines = [
        "apiVersion: net.catalyst.io/v1alpha1",
        "kind: CatalystOnionApp",
        f"metadata: {{name: {name}, namespace: {NS}}}",
        "spec:",
        "  backend: {service: x, port: 80, selector: {a: b}}",
        "  identity: {claimName: onion-cel-dummy}",
        "  vpn: {secretRef: {name: protonvpn-v3, key: tor-onion}}",
    ]
    mode = client_auth["mode"]
    if "clients" not in client_auth:
        lines.append(f"  clientAuth: {{mode: {mode}}}")
    elif not client_auth["clients"]:
        lines.append(f"  clientAuth: {{mode: {mode}, clients: []}}")
    else:
        entries = ", ".join(
            f'{{name: {c["name"]}, publicKey: "{c["publicKey"]}"}}' for c in client_auth["clients"]
        )
        lines.append(f"  clientAuth: {{mode: {mode}, clients: [{entries}]}}")
    return "\n".join(lines) + "\n"


_CEL_CASES = [
    pytest.param(
        "authorized-with-client", {"mode": "Authorized", "clients": [{"name": "op1", "publicKey": _DUMMY_PUBKEY}]},
        True, id="Authorized+one-valid-client=ADMITTED",
    ),
    pytest.param(
        "authorized-no-clients-key", {"mode": "Authorized"},
        False, id="Authorized+clients-absent=REJECTED",
    ),
    pytest.param(
        "authorized-empty-clients", {"mode": "Authorized", "clients": []},
        False, id="Authorized+clients-empty=REJECTED",
    ),
    pytest.param(
        "public-no-clients", {"mode": "Public"},
        True, id="Public=ADMITTED",
    ),
    pytest.param(
        "public-with-client", {"mode": "Public", "clients": [{"name": "op1", "publicKey": _DUMMY_PUBKEY}]},
        False, id="Public+client-listed=REJECTED",
    ),
]


@pytest.mark.parametrize("name,client_auth,admitted", _CEL_CASES)
def test_cel_rules_exercise_all_five_cases(name, client_auth, admitted):
    """A guard never seen to fail has not been tested. The offline suite only asserts
    substrings of the rule text, so an operator inversion (!= -> ==, || -> &&) would pass
    unnoticed there; this is the only place the rule actually executes."""
    manifest = _manifest(f"onion-cel-{name}", client_auth)
    proc = _kubectl_run("apply", "--dry-run=server", "-f", "-", input_=manifest)
    if admitted:
        assert proc.returncode == 0, f"expected ADMITTED, got exit {proc.returncode}:\n{proc.stderr}"
    else:
        assert proc.returncode != 0, f"expected REJECTED, got exit 0 (admitted):\n{proc.stdout}"
        assert "clientAuth" in proc.stderr, f"rejection did not come from the clientAuth CEL rule:\n{proc.stderr}"
