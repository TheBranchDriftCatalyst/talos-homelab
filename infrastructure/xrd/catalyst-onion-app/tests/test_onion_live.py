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


def _skip_unless_live():
    # POSTURE_LIVE, not the `live` fixture: that fixture is defined in tests/conftest.py,
    # and pytest scopes conftest fixtures by directory, so a suite co-located under
    # infrastructure/base/ cannot see it -- "fixture not found" even when --live is
    # passed. conftest.py propagates this env flag for exactly that case. The
    # pytest.mark.live marker alone is a label for `pytest -m live` selection; it does
    # not skip anything by itself, so every test here must self-skip without it.
    if os.environ.get("POSTURE_LIVE") != "1":
        pytest.skip("requires --live")


@pytest.fixture(autouse=True)
def _require_live():
    _skip_unless_live()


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


def _objects():
    out = _kubectl("get", "objects.kubernetes.m.crossplane.io", "-A", "-o", "json")
    return [o for o in json.loads(out)["items"]
            if _composed_manifest_label(o) == "catalyst-onion-app"]


@pytest.fixture(scope="module")
def composed():
    """The Object wrappers this claim rendered. Fails loudly when empty: an empty list
    makes every assertion downstream pass vacuously, which is how a Deployment that was
    never created survived a green 8/8 acceptance run."""
    # MODULE-SCOPED fixtures are set up BEFORE function-scoped autouse ones, so the
    # autouse _require_live gate above does not cover this; without its own check the
    # fixture shells out to kubectl on every offline run.
    _skip_unless_live()
    objs = _objects()
    assert objs, (
        "no composed Objects found at all -- apply the smoke claim first (see the manual "
        "steps in the fix-wave report); an empty list passes every check below vacuously"
    )
    return objs


# What the four Objects must become, by the names the composition derives from the XR.
# provider-kubernetes defaults each manifest's metadata.name from its Object's name.
_EXPECTED_OBJECTS = [
    ("deploy", CLAIM),
    ("networkpolicy", f"{CLAIM}-control"),
    ("configmap", f"{CLAIM}-torrc"),
    ("configmap", f"{CLAIM}-onion-clients"),
]


def test_claim_emits_exactly_four_objects(composed):
    kinds = sorted(o["spec"]["forProvider"]["manifest"]["kind"] for o in composed)
    assert kinds == ["ConfigMap", "ConfigMap", "Deployment", "NetworkPolicy"]


def test_every_composed_object_reports_synced(composed):
    """THE WRAPPER IS NOT THE OBJECT. Reading spec.forProvider.manifest.kind -- as this
    file originally did -- reads a field that exists the moment Crossplane renders the
    Object CR, whether or not provider-kubernetes ever applied it. The composed Deployment
    was rejected by the API server for a missing spec.selector for the entire life of this
    composite, three Objects of four were applied, and this gate reported 8/8 green.

    Synced=False is where that shows up, so it is read here, with the provider's own
    message surfaced on failure."""
    for o in composed:
        name = o["metadata"]["name"]
        conds = {c["type"]: c for c in o.get("status", {}).get("conditions", [])}
        synced = conds.get("Synced")
        assert synced is not None, f"{name}: no Synced condition at all"
        assert synced["status"] == "True", (
            f"{name}: Synced={synced['status']} "
            f"({synced.get('reason')}: {synced.get('message')})"
        )


@pytest.mark.parametrize("kind,name", _EXPECTED_OBJECTS,
                         ids=[f"{k}/{n}" for k, n in _EXPECTED_OBJECTS])
def test_the_composed_object_actually_exists_in_the_cluster(kind, name):
    """And the other half: ask the API server for the real object, by kind and name. A
    Synced condition is the provider's opinion; this is the cluster's."""
    proc = _kubectl_run("get", kind, name, "-n", NS, "-o", "name")
    assert proc.returncode == 0, (
        f"{kind}/{name} does not exist in {NS} -- the Object wrapper rendered and the "
        f"object it describes was never created:\n{proc.stderr}"
    )


@pytest.fixture(scope="module")
def live_deployment(composed):
    _skip_unless_live()
    out = _kubectl("get", "deploy", CLAIM, "-n", NS, "-o", "json")
    assert out, f"deploy/{CLAIM} does not exist in {NS}"
    return json.loads(out)


def test_live_deployment_selector_matches_its_pod_template(live_deployment):
    """The C1 invariant, read off the running object rather than the YAML: a Deployment
    with no selector cannot exist at all, so merely getting here proves the fix -- and the
    equality below proves it is the right selector rather than an arbitrary one."""
    selector = live_deployment["spec"]["selector"]["matchLabels"]
    labels = live_deployment["spec"]["template"]["metadata"]["labels"]
    assert selector, "empty selector: matches every pod in the namespace"
    assert selector.items() <= labels.items()
    assert selector.get("catalyst.io/onion-app") == CLAIM, (
        "the selector must be this instance's label, or two claims in one namespace "
        "select each other's pods"
    )


def test_live_network_policy_is_scoped_to_this_pod_not_the_namespace(live_deployment):
    """The C3 invariant, measured against the namespace's actual pods. An absent or empty
    podSelector selects EVERY pod here -- including the backend Service's own -- and the
    old assertion checked ports and policyTypes, never blast radius.

    The vacuity guard matters: in a namespace holding only this composite's pod, 'selects
    my pod' and 'selects everything' are the same set, and the test would pass either way.
    """
    np = json.loads(_kubectl("get", "networkpolicy", f"{CLAIM}-control", "-n", NS, "-o", "json"))
    pod_selector = np["spec"].get("podSelector", {}).get("matchLabels")
    assert pod_selector, "absent/empty podSelector: the policy isolates the whole namespace"
    assert pod_selector == live_deployment["spec"]["selector"]["matchLabels"]

    selector_arg = ",".join(f"{k}={v}" for k, v in pod_selector.items())
    def names(*extra):
        out = _kubectl("get", "pods", "-n", NS, *extra, "-o", "json")
        return {p["metadata"]["name"] for p in json.loads(out)["items"]}

    selected = names("-l", selector_arg)
    every = names()
    assert selected, (
        f"the policy selects NO pod in {NS} -- and a policy that selects nothing is "
        "indistinguishable from one that works"
    )
    assert selected <= every
    assert every - selected, (
        f"every pod in {NS} matches this policy's podSelector -- either the selector is "
        "namespace-wide, or this namespace holds nothing else and the check is vacuous; "
        f"pods: {sorted(every)}"
    )


def test_live_authorized_clients_configmap_carries_the_claims_keys():
    """The C4 invariant, against the rendered ConfigMap. `Public` and `Authorized` used to
    render byte-identical objects: the operator was forced by CEL to supply real x25519
    keys, and tor got an empty authorized_clients/ -- a descriptor any client can decrypt,
    i.e. a PUBLIC onion with documentary evidence of a gate. Compares the ConfigMap's
    contents against the claim's own spec."""
    claim = json.loads(_kubectl("get", "catalystonionapps.net.catalyst.io", CLAIM,
                                "-n", NS, "-o", "json"))
    client_auth = claim["spec"]["clientAuth"]
    cm = json.loads(_kubectl("get", "configmap", f"{CLAIM}-onion-clients", "-n", NS, "-o", "json"))
    data = cm.get("data") or {}

    if client_auth["mode"] == "Public":
        assert data == {}, f"Public mode must author no client file, got {sorted(data)}"
        return

    expected = {c["publicKey"] for c in client_auth["clients"]}
    assert set(data.values()) == expected, (
        f"the ConfigMap carries {sorted(data.values())} but the claim authorises "
        f"{sorted(expected)}"
    )
    assert all(k.endswith(".auth") for k in data), (
        f"tor reads only *.auth in authorized_clients/, got {sorted(data)}"
    )
    assert len(data) == len(client_auth["clients"])


def test_live_torrc_points_at_the_backend_the_claim_names():
    """The template is rendered by Crossplane, not by this suite, and the two do not agree:
    Crossplane passes the composite over a protobuf Struct whose only numeric type is
    double, so %[2]d on spec.backend.port wrote

        HiddenServicePort 80 onion-smoke-backend:%!d(float64=8080)

    into the ConfigMap the cluster actually held -- a torrc tor cannot parse -- while every
    offline render of the same template produced a clean 8080, because Python's str.format
    converts what Go's %d refuses to. Only the rendered-in-cluster text settles it."""
    claim = json.loads(_kubectl("get", "catalystonionapps.net.catalyst.io", CLAIM,
                                "-n", NS, "-o", "json"))["spec"]
    torrc = json.loads(_kubectl("get", "configmap", f"{CLAIM}-torrc", "-n", NS,
                                "-o", "json"))["data"]["torrc"]

    expect = f"HiddenServicePort 80 {claim['backend']['service']}:{claim['backend']['port']}"
    assert expect in torrc, f"expected {expect!r}, torrc reads:\n{torrc}"
    assert "%!" not in torrc, f"a Go format verb failed to render:\n{torrc}"

    sub_path = claim["identity"].get("subPath", "onion")
    assert f"HiddenServiceDir /var/lib/tor/data/{sub_path}" in torrc


def test_composite_owns_no_pvc_and_no_namespace(composed):
    """The decision the whole design rests on, checked against the live API."""
    kinds = {o["spec"]["forProvider"]["manifest"]["kind"] for o in composed}
    assert "PersistentVolumeClaim" not in kinds
    assert "Namespace" not in kinds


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
