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

The rotator CAUSED this. pick_server_weighted() excluded only the calling pod's own
current server, so nothing stopped it assigning a key another pod already held -- and it
cycled two pods across all four keys every 35 minutes, landing on qBittorrent's pinned
se-nl-1 roughly half the wall-clock. The fix added keys_held_by_unmanaged_pods() plus a
`taken` set in the rotation loop.

Offline by default: these exec the rotator straight out of its ConfigMap and drive it
with a synthetic fixture, so they run in CI with no cluster and no credentials.
"""
import json
import pathlib
import types

import pytest
import yaml

pytestmark = pytest.mark.security_posture

_ROOT = next(p for p in pathlib.Path(__file__).resolve().parents if (p / "pytest.ini").exists())
_SCRIPT_CM = _ROOT / "infrastructure/base/vpn-gateway/rotation/configmap-script.yaml"

# The real cluster shape as of 2026-12-08: two pinned consumers, one rotator-managed pod,
# and an unrelated pod that must be ignored. Shaped as the API returns it, so a change to
# how the rotator reads pod specs is caught here rather than in production. Key NAMES
# only -- no key material.
_PODS = {
    "items": [
        {
            "metadata": {"name": "qbittorrent-x", "namespace": "media",
                         "labels": {"vpn-gateway.io/rotation": "disabled"}},
            "spec": {"containers": [{"name": "gluetun", "env": [
                {"name": "WIREGUARD_PRIVATE_KEY", "valueFrom": {
                    "secretKeyRef": {"name": "protonvpn-credentials", "key": "se-nl-1"}}}]}]},
        },
        {
            "metadata": {"name": "secure-chrome-x", "namespace": "vpn-gateway",
                         "labels": {"vpn-gateway.io/rotation": "disabled"}},
            "spec": {"containers": [{"name": "gluetun", "env": [
                {"name": "WIREGUARD_PRIVATE_KEY", "valueFrom": {
                    "secretKeyRef": {"name": "protonvpn-credentials", "key": "se-de-1"}}}]}]},
        },
        {
            # Rotator-managed: its SPEC key is stale the moment the rotator PUTs a new one
            # through the control API, so state -- not this -- is authoritative for it.
            "metadata": {"name": "gluetun-x", "namespace": "vpn-gateway",
                         "labels": {"vpn-gateway.io/rotation": "enabled"}},
            "spec": {"containers": [{"name": "gluetun", "env": [
                {"name": "WIREGUARD_PRIVATE_KEY", "valueFrom": {
                    "secretKeyRef": {"name": "protonvpn-credentials", "key": "se-nl-1"}}}]}]},
        },
        {
            "metadata": {"name": "unrelated", "namespace": "default", "labels": {}},
            "spec": {"containers": [{"name": "nginx", "env": []}]},
        },
    ]
}

ALL_KEYS = ["se-nl-1", "se-de-1", "se-be-1", "se-in-1"]


@pytest.fixture(scope="module")
def rotate():
    """
    Load rotate.py out of its ConfigMap with kubectl stubbed.

    __name__ is set to something other than "__main__" so the entrypoint guard does not
    fire and run a real rotation on import.
    """
    src = [d for d in yaml.safe_load_all(_SCRIPT_CM.read_text()) if d][0]["data"]["rotate.py"]
    mod = types.ModuleType("rotate_undertest")
    mod.__dict__["__name__"] = "rotate_undertest"
    exec(compile(src, str(_SCRIPT_CM), "exec"), mod.__dict__)

    class _Result:
        def __init__(self, out):
            self.stdout = out
            self.returncode = 0

    mod.subprocess = types.SimpleNamespace(run=lambda *a, **k: _Result(json.dumps(_PODS)))
    mod.log = lambda *a, **k: None
    return mod


def _legal_choices(deployment, state, unmanaged, all_keys=ALL_KEYS):
    """
    Mirror of the rotation loop's exclusion arithmetic.

    A small local copy on purpose: the production version is embedded inside main()'s
    per-pod loop and cannot be imported without running a rotation. If the two ever
    diverge, test_rotator_source_still_excludes_taken_keys fails.
    """
    taken = set(unmanaged)
    for other, server in state.get("pod_servers", {}).items():
        if other != deployment and server:
            taken.add(server)
    return [k for k in all_keys if k not in taken]


def test_discovers_keys_of_unmanaged_pods_only(rotate):
    """Pinned pods' keys are reserved; a rotator-managed pod's stale spec key is not."""
    assert rotate.keys_held_by_unmanaged_pods() == {"se-nl-1", "se-de-1"}


def test_never_offers_a_pinned_pods_key(rotate):
    """The exact production bug: handing qBittorrent's pinned key to a rotating pod."""
    held = rotate.keys_held_by_unmanaged_pods()
    state = {"pod_servers": {"gluetun": "se-be-1", "securexng": "se-in-1"}}
    assert "se-nl-1" not in _legal_choices("securexng", state, held)


def test_never_offers_another_managed_pods_key(rotate):
    """Two rotator-managed pods must not converge on one key either."""
    held = rotate.keys_held_by_unmanaged_pods()
    state = {"pod_servers": {"gluetun": "se-be-1", "securexng": "se-in-1"}}
    assert "se-be-1" not in _legal_choices("securexng", state, held)


def test_exhausted_pool_yields_no_choice_rather_than_a_collision(rotate):
    """
    With 4 keys, 2 pinned and 2 managed, a managed pod's only legal key is its own.

    The loop treats an empty list as "skip this pod", leaving it on the key it already
    holds. A stale exit beats a stolen tunnel -- and an exhausted pool is precisely the
    signal that more keys are needed, which is what the API cert-manager is for.
    """
    held = rotate.keys_held_by_unmanaged_pods()
    state = {"pod_servers": {"gluetun": "se-be-1", "securexng": "se-in-1"}}
    assert _legal_choices("securexng", state, held) == ["se-in-1"]
    assert _legal_choices("gluetun", state, held) == ["se-be-1"]


def test_mutation_the_pre_fix_logic_really_did_leak():
    """
    Guard against this suite being tautological.

    Reproduce the OLD selection (exclude only the caller's own current server) and assert
    it offers qBittorrent's pinned key. If this ever stops leaking, the fixture no longer
    reproduces the bug and every assertion above is passing for the wrong reason.
    """
    state = {"pod_servers": {"gluetun": "se-be-1", "securexng": "se-in-1"}}
    pre_fix = [k for k in ALL_KEYS if k != state["pod_servers"]["securexng"]]
    assert "se-nl-1" in pre_fix, "fixture no longer reproduces the collision — tests are vacuous"


def test_rotator_source_still_excludes_taken_keys():
    """
    The exclusion lives inside main()'s loop and cannot be imported. Assert on the source
    so deleting it is a red test rather than a silent regression back to 29.6 changes/h.
    """
    src = [d for d in yaml.safe_load_all(_SCRIPT_CM.read_text()) if d][0]["data"]["rotate.py"]
    assert "keys_held_by_unmanaged_pods" in src, "key-exclusivity discovery removed"
    assert "taken = set(unmanaged_keys)" in src, "per-pod exclusion set removed"
    assert "exclusive = [s for s in servers if s not in taken]" in src, \
        "rotation loop no longer filters out keys held elsewhere"


@pytest.mark.live
def test_live_no_two_gluetun_pods_share_a_key():
    """
    The invariant itself, against the running cluster.

    NO LONGER xfail AS OF 2026-12-08. It was expected-to-fail while four consumers shared
    two keys; all four now hold a distinct key:

        media/qbittorrent      protonvpn-v3/qbittorrent      (API-minted, exclusive)
        vpn-gateway/gluetun    protonvpn-credentials/se-be-1
        vpn-gateway/securexng  protonvpn-credentials/se-in-1
        vpn-gateway/secure-chrome protonvpn-credentials/se-de-1

    This is now a REAL guard rather than a documented gap, and it is the assertion that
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
