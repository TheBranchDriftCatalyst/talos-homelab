"""
One ProtonVPN WireGuard key = one live session. Prove nothing hands the same key twice.

WHY THIS SUITE EXISTS
---------------------
ProtonVPN identifies a WireGuard peer SOLELY by its key and permits one live session per
key, killing duplicates. Two pods on one key means Proton's peer table is overwritten by
whichever side handshook last, the loser's tunnel endpoint is stolen, and its NAT-PMP
lease goes with it -- so its forwarded port churns and the torrent client sits
`firewalled` while still downloading happily, which is what made this so hard to spot.

Measured over 72h (docs/troubleshooting/2026-12-08-qbittorrent-vpn-subsystem.md):

    se-nl-1 HELD by a sibling:  32.8h,  972 port changes  ->  29.6 / hour
    se-nl-1 FREE:               39.1h,   89 port changes  ->   2.3 / hour

13x, gated cleanly on contention.

WHAT THIS SUITE USED TO DO, AND WHY IT CHANGED (TALOS-2owu.7)
-------------------------------------------------------------
The rotator CAUSED the original collision: pick_server_weighted() excluded only the
calling pod's own current server, so nothing stopped it assigning a key another pod
already held. Six offline tests here exec'd rotate.py straight out of its ConfigMap and
drove it with a synthetic fixture, proving the fix held.

That rotator is suspended and being deleted. Tests that exec a deleted script are not a
guard, they are a build error -- so the offline half is re-homed rather than dropped.
It now asserts the invariant where THIS repository can still be wrong: the manifests.

THREE LAYERS, AND THEY CATCH DIFFERENT MISTAKES
-----------------------------------------------
    this file, offline   no two committed consumers share a slot; every key-bearing
                         workload has an owner; each is a singleton. Catches the
                         mistake IN REVIEW, before anything reaches a cluster.
    the operator (Go)    slot derivation, the admission webhook, and the VPNKeyClaim
                         compare-and-swap. Lives in the sister repo and is guarded by
                         ITS CI -- this suite deliberately does not reach across.
    this file, live      the running cluster, at the bottom. The last word.

The offline tests are hermetic: no kubectl, no cluster, no credentials. They resolve
each kustomization's `resources:` list in pure Python, so a manifest that is NOT built
-- secure-webtop.yaml, which still carries a legacy key and is referenced by nothing --
is correctly invisible here rather than a permanent false positive someone would
eventually silence.
"""
import json
import pathlib

import pytest
import yaml

pytestmark = pytest.mark.security_posture

_ROOT = next(p for p in pathlib.Path(__file__).resolve().parents if (p / "pytest.ini").exists())

# Where consumers are declared, and where the workloads that hold keys are built from.
_CONSUMER_DIR = _ROOT / "infrastructure/base/protonvpn-cert-manager/consumers"
_WORKLOAD_DIRS = [
    _ROOT / "infrastructure/base/vpn-gateway",
    _ROOT / "applications/downloads/qbittorrent",
]


# ---------------------------------------------------------------------------------
# Pure helpers, separated from the assertions SO THE ASSERTIONS CAN BE PROVEN TO FAIL.
# Every check below is exercised twice: once against the real manifests, and once
# against a synthetic fixture carrying the exact defect it exists to catch. A guard
# that has only ever run against known-good input has not been tested.
# ---------------------------------------------------------------------------------

def _docs_in(path: pathlib.Path):
    """Every YAML document reachable from a kustomization's `resources:` list.

    Resolves one level of directory nesting, which is all this tree uses. A file not
    listed in `resources:` is NOT built and is deliberately not returned -- otherwise
    an orphaned manifest would fail this suite forever, and the tempting fix would be
    to weaken the check rather than delete the orphan.
    """
    kust = path / "kustomization.yaml"
    if not kust.exists():
        return
    for entry in (yaml.safe_load(kust.read_text()) or {}).get("resources", []) or []:
        target = path / entry
        if target.is_dir():
            yield from _docs_in(target)
            continue
        if not target.exists():
            continue
        for doc in yaml.safe_load_all(target.read_text()):
            if doc:
                yield doc


def slot_of(consumer: dict) -> tuple:
    """The SLOT a VPNConsumer occupies: (providerRef, namespace, secret name, key).

    This tuple IS the identity the whole component is built around -- the operator
    hashes exactly these four fields into the VPNKeyClaim name, which is what makes
    the claim's CREATE a compare-and-swap in etcd. Two consumers resolving to one slot
    is the original bug, stated as data.
    """
    spec = consumer["spec"]
    ref = spec["credentialSecret"]
    return (spec["providerRef"], consumer["metadata"]["namespace"], ref["name"], ref["key"])


def key_refs_in(doc: dict) -> list:
    """(secretName, secretKey) for every WIREGUARD_PRIVATE_KEY a workload mounts."""
    spec = doc.get("spec") or {}
    pod = (spec.get("template") or {}).get("spec") or (spec if doc.get("kind") == "Pod" else None)
    if not pod:
        return []
    out = []
    for container in pod.get("containers") or []:
        for env in container.get("env") or []:
            if env.get("name") != "WIREGUARD_PRIVATE_KEY":
                continue
            ref = (env.get("valueFrom") or {}).get("secretKeyRef") or {}
            if ref.get("name") and ref.get("key"):
                out.append((ref["name"], ref["key"]))
    return out


def duplicate_slots(consumers: list) -> dict:
    """Slots claimed by more than one consumer. An empty dict means the invariant holds."""
    seen = {}
    for c in consumers:
        seen.setdefault(slot_of(c), []).append(
            f"{c['metadata']['namespace']}/{c['metadata']['name']}")
    return {k: v for k, v in seen.items() if len(v) > 1}


def surging_workloads(docs: list) -> dict:
    """Key-bearing workloads that can ever run two pods at once.

    replicas > 1 is the obvious case. RollingUpdate on a replicas:1 Deployment is the
    SUBTLE one and the reason this check exists: the default maxSurge of 25% rounds UP
    to 1, so every single rollout briefly runs two pods presenting the SAME key. That
    collision is transient and self-healing, which is exactly why it reads as "flaky
    VPN" rather than as a configuration error.
    """
    bad = {}
    for d in docs:
        if not key_refs_in(d):
            continue
        name = f"{d['kind']}/{d['metadata']['name']}"
        spec = d.get("spec") or {}
        replicas = spec.get("replicas", 1)
        if replicas is not None and replicas > 1:
            bad[name] = f"replicas: {replicas}"
            continue
        if d.get("kind") == "Deployment":
            strategy = (spec.get("strategy") or {}).get("type")
            if strategy != "Recreate":
                bad[name] = f"strategy: {strategy or 'RollingUpdate (default)'}"
    return bad


# ---------------------------------------------------------------------------------
# Fixtures over the real tree. Both refuse to hand back an empty set, because a suite
# that passes because it found nothing is the failure mode this whole component exists
# to make impossible.
# ---------------------------------------------------------------------------------

@pytest.fixture(scope="module")
def consumers():
    out = [d for d in _docs_in(_CONSUMER_DIR) if d.get("kind") == "VPNConsumer"]
    assert out, (
        f"no VPNConsumers built from {_CONSUMER_DIR} -- this suite would pass "
        "vacuously, which is worse than failing")
    return out


@pytest.fixture(scope="module")
def workloads():
    out = [d for dir_ in _WORKLOAD_DIRS for d in _docs_in(dir_)]
    assert any(key_refs_in(d) for d in out), (
        "no built workload mounts WIREGUARD_PRIVATE_KEY -- the fixture no longer "
        "reaches the manifests it is supposed to guard")
    return out


# ---------------------------------------------------------------------------------
# The invariant, against the committed manifests.
# ---------------------------------------------------------------------------------

def test_no_two_consumers_declare_the_same_slot(consumers):
    """THE ORIGINAL BUG, caught at review time instead of by port churn days later."""
    dupes = duplicate_slots(consumers)
    assert not dupes, f"slot claimed by more than one VPNConsumer: {dupes}"


def test_the_duplicate_check_can_actually_fail(consumers):
    """Plant the collision and require the checker to report it."""
    victim = consumers[0]
    clone = json.loads(json.dumps(victim))
    clone["metadata"]["name"] = victim["metadata"]["name"] + "-clone"
    dupes = duplicate_slots(consumers + [clone])
    assert dupes, "duplicate_slots() did not flag two consumers sharing one slot"
    assert any(len(v) > 1 for v in dupes.values())


def test_every_key_bearing_workload_has_a_consumer(consumers, workloads):
    """
    No UNMANAGED peer may be built.

    A gluetun pod holding a key no VPNConsumer claims is invisible to the operator: it
    cannot be rotated, renewed or even reported, yet Proton counts it as a live
    session. That is the shape the original collision takes if it returns, and the
    reason the key board enumerates PODS rather than consumers.
    """
    owned = {(secret, key) for _, _, secret, key in map(slot_of, consumers)}
    orphans = {}
    for d in workloads:
        for ref in key_refs_in(d):
            if ref not in owned:
                orphans[f"{d['kind']}/{d['metadata']['name']}"] = f"{ref[0]}:{ref[1]}"
    assert not orphans, (
        f"workloads mount a WireGuard key no VPNConsumer claims: {orphans}. "
        "Either add a consumer or stop building the workload.")


def test_the_unmanaged_peer_check_can_actually_fail(consumers):
    """A workload on a key nobody claims must not be mistaken for an owned one."""
    planted = {
        "kind": "Deployment",
        "metadata": {"name": "rogue-gluetun"},
        "spec": {"template": {"spec": {"containers": [{
            "name": "gluetun",
            "env": [{"name": "WIREGUARD_PRIVATE_KEY", "valueFrom": {
                "secretKeyRef": {"name": "protonvpn-credentials", "key": "se-nl-1"}}}],
        }]}}},
    }
    refs = key_refs_in(planted)
    assert refs, "planted fixture no longer carries a key -- the proof is vacuous"
    owned = {(secret, key) for _, _, secret, key in map(slot_of, consumers)}
    assert refs[0] not in owned, "the rogue key is claimed; the fixture is not a collision"


def test_key_bearing_workloads_cannot_run_two_pods(workloads):
    """replicas:1 AND Recreate. A rollout that surges is a two-session window."""
    bad = surging_workloads(workloads)
    assert not bad, (
        f"these can run two pods on one WireGuard key: {bad}. replicas must be 1 and "
        "a Deployment's strategy must be Recreate.")


@pytest.mark.parametrize("defect,expected", [
    ({"replicas": 2, "strategy": {"type": "Recreate"}}, "replicas: 2"),
    ({"replicas": 1, "strategy": {"type": "RollingUpdate"}}, "strategy: RollingUpdate"),
    ({"replicas": 1}, "strategy: RollingUpdate (default)"),
])
def test_the_surge_check_can_actually_fail(defect, expected):
    """
    All three arms, including the DEFAULT one.

    The bare-spec case matters most: a Deployment with no strategy block is the easiest
    thing in the world to write, and it is the silent two-peer window.
    """
    planted = {
        "kind": "Deployment",
        "metadata": {"name": "surger"},
        "spec": {**defect, "template": {"spec": {"containers": [{
            "name": "gluetun",
            "env": [{"name": "WIREGUARD_PRIVATE_KEY", "valueFrom": {
                "secretKeyRef": {"name": "protonvpn-v3", "key": "gateway"}}}],
        }]}}},
    }
    bad = surging_workloads([planted])
    assert bad == {"Deployment/surger": expected}, f"got {bad}, want {expected}"


def test_independent_private_and_shared_slots(consumers):
    """Count both styles of credentials so a one-consumer fleet cannot hide collisions."""
    bundle = list(_docs_in(_CONSUMER_DIR.parent))
    chain = next(d for d in bundle if d["kind"] == "VPNChain" and d["metadata"]["name"] == "shared-chain")
    providers = {d["metadata"]["name"]: d["spec"]["credentials"] for d in bundle if d["kind"] == "VPNProvider"}
    slots = [slot_of(c)[1:] for c in consumers]
    for hop in chain["spec"]["hops"]:
        ref = providers[hop["providerRef"]]
        slots.append((ref["namespace"], ref["name"], "wg0.conf"))
    assert len(set(slots)) == len(slots) >= 3, "missing or duplicated VPN identity"


@pytest.mark.live
def test_live_no_two_gluetun_pods_share_a_key():
    """
    The invariant itself, against the running cluster.

    qBittorrent and the shared gateway have independent identities.
    The browser and search pods only consume the gateway HTTP proxy.

    This is a REAL guard rather than a documented gap, and it is the assertion that
    would have caught the original bug at review time. If it goes red, a key is shared
    again and the 13x port churn is back.
    """
    import os
    import subprocess
    from collections import defaultdict

    # POSTURE_LIVE, not the `live` fixture: that fixture is defined in tests/conftest.py
    # and pytest scopes fixtures by directory, so a suite co-located under
    # infrastructure/base/ cannot see it and errors with "fixture not found" even when
    # --live is passed. conftest propagates this env flag for exactly that case.
    if os.environ.get("POSTURE_LIVE") != "1":
        pytest.skip("requires --live")

    out = subprocess.run(["kubectl", "get", "pods", "-A", "-o", "json"],
                         capture_output=True, text=True, check=True).stdout
    by_key = defaultdict(list)
    for item in json.loads(out).get("items", []):
        meta = item["metadata"]
        for c in item.get("spec", {}).get("containers", []):
            if c.get("name") != "gluetun":
                continue
            for e in c.get("env", []):
                if e.get("name") != "WIREGUARD_PRIVATE_KEY":
                    continue
                key = e.get("valueFrom", {}).get("secretKeyRef", {}).get("key")
                if key:
                    by_key[key].append(f"{meta['namespace']}/{meta['name']}")

    shared = {k: v for k, v in by_key.items() if len(v) > 1}
    assert not shared, f"WireGuard keys held by more than one live pod: {shared}"


def test_shared_proxy_boundary(workloads, consumers):
    by_name = {d["metadata"]["name"]: d for d in workloads if d.get("kind") == "Deployment"}
    policy = next(d["spec"] for d in workloads if d.get("kind") == "NetworkPolicy"
                  and d["metadata"]["name"] == "proxy-clients")
    assert policy["policyTypes"] == ["Egress"]
    assert policy["egress"] == [{
        "to": [{"podSelector": {"matchLabels": {"vpn.catalyst.io/chain": "shared-chain"}}}],
        "ports": [{"port": 8080, "protocol": "TCP"}],
    }]
    labels = policy["podSelector"]["matchLabels"]
    assert labels == {"vpn-gateway.io/egress": "proxy"}
    assert {(c["metadata"]["namespace"], c["metadata"]["name"]) for c in consumers} == {
        ("downloads", "qbittorrent"), ("vpn", "ahmia"),
        ("vpn-gateway", "tor-browser"), ("tor-onion", "tor-onion"),
    }
    service = next(d["spec"] for d in workloads if d.get("kind") == "Service"
                   and d["metadata"]["name"] == "gluetun")
    assert service["selector"] == {"vpn.catalyst.io/chain": "shared-chain"}
    assert service["ports"] == [{"name": "http-proxy", "port": 8080, "targetPort": 8080, "protocol": "TCP"}]
    for name, setting in [("secure-chrome", "ProxySettings"), ("securexng", "all://")]:
        pod = by_name[name]["spec"]["template"]
        assert labels.items() <= pod["metadata"]["labels"].items()
        assert not key_refs_in(by_name[name])
        assert all(c["metadata"]["name"] != name for c in consumers)
        # The Pod API defaults an omitted enableServiceLinks to true.
        assert pod["spec"].get("enableServiceLinks", True) is True
        script = next(i["args"][0] for i in pod["spec"]["initContainers"] if i["name"] == "proxy-config")
        assert "GLUETUN_SERVICE_HOST:?" in script and ":8080" in script and setting in script


def test_lan_proxy_is_an_authenticated_client_of_the_shared_gateway(workloads):
    docs = {d["kind"]: d for d in workloads if d.get("metadata", {}).get("name") == "lan-proxy"}
    ingress = docs["IngressRouteTCP"]["spec"]
    assert ingress["entryPoints"] == ["websecure"]
    assert ingress["tls"]["passthrough"] is True
    assert ingress["routes"] == [{
        "match": "HostSNI(`vpn-gateway.talos00`)",
        "middlewares": [{"name": "lan-proxy"}],
        "services": [{"name": "lan-proxy", "port": 8443}],
    }]
    assert docs["MiddlewareTCP"]["spec"]["ipAllowList"]["sourceRange"] == ["192.168.1.0/24"]
    template = docs["Deployment"]["spec"]["template"]
    assert template["metadata"]["labels"]["vpn-gateway.io/egress"] == "proxy"
    assert not key_refs_in(docs["Deployment"])
    cfg = docs["ConfigMap"]["data"]["haproxy.cfg"]
    assert "bind :8443 ssl" in cfg
    assert cfg.count("status 407") == 2
    assert "default_backend challenge" in cfg and "default_backend shared" not in cfg
    assert cfg.count("use_backend shared") == 1
    assert cfg.index("use_backend shared if authenticated") < cfg.index("del-header Proxy-Authorization")
    assert "${GLUETUN_SERVICE_HOST}:8080" in cfg
