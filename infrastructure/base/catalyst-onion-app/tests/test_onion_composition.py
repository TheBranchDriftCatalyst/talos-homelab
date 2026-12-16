"""What the composition emits, and -- more importantly -- what it must never emit.

NO CLUSTER. Reads composition.yaml and asserts the shape of the embedded manifests.
"""
from pathlib import Path

import pytest
import yaml

_ROOT = next(p for p in Path(__file__).resolve().parents if (p / "pytest.ini").exists())
COMPOSITION = _ROOT / "infrastructure/base/catalyst-onion-app/composition.yaml"

pytestmark = pytest.mark.security_posture


@pytest.fixture(scope="module")
def comp():
    return yaml.safe_load(COMPOSITION.read_text())


@pytest.fixture(scope="module")
def resources(comp):
    step = next(s for s in comp["spec"]["pipeline"] if s["step"] == "patch-and-transform")
    return {r["name"]: r for r in step["input"]["resources"]}


def test_composition_identity(comp):
    assert comp["apiVersion"] == "apiextensions.crossplane.io/v1"
    assert comp["metadata"]["name"] == "catalyst-onion-app"
    assert comp["spec"]["mode"] == "Pipeline"
    assert comp["spec"]["compositeTypeRef"]["kind"] == "CatalystOnionApp"


def test_every_composed_object_is_a_namespaced_object_wrapper(resources):
    for name, r in resources.items():
        base = r["base"]
        assert base["apiVersion"] == "kubernetes.m.crossplane.io/v1alpha1", name
        assert base["kind"] == "Object", name


@pytest.mark.parametrize("forbidden_kind", ["Namespace", "PersistentVolumeClaim",
                                            "VPNConsumer", "Secret", "Job"])
def test_composition_never_emits(forbidden_kind, resources):
    """Namespace: an ArgoCD prune deletes it and cascades to other controllers' objects.
    PVC: the only unrecoverable object in the graph. VPNConsumer: operator-owned, and a
    duplicate key silently steals another workload's tunnel. Secret: the provider wiring
    deliberately grants no rights to them. Job: a Job spec is immutable, so a composed Job
    wedges permanently on the first spec change -- Crossplane has no BeforeHookCreation."""
    blob = yaml.safe_dump([r["base"] for r in resources.values()])
    assert f"kind: {forbidden_kind}" not in blob


def test_torrc_keeps_the_daemon_from_becoming_a_proxy(resources):
    torrc = resources["torrc"]["base"]["spec"]["forProvider"]["manifest"]
    body = torrc["data"]["torrc"]
    assert "SocksPort 0" in body, "a SOCKS port would make this a proxy for anything in the pod"
    assert "HiddenServiceVersion 3" in body
    # DataDirectory must be a CHILD of the mount: the NFS root is root-owned and fsGroup
    # grants access without ownership, so tor refuses to start on the root itself.
    assert "DataDirectory /var/lib/tor/data" in body
    assert "HiddenServiceDir /var/lib/tor/data/" in body


def test_authorized_clients_configmap_exists_in_both_modes(resources):
    """Emitted even under Public, empty. The directory's state is then explicit in git
    rather than being the absence of a file -- which is the difference between a
    deliberate public service and one that went public because something was missed."""
    assert "onion-clients" in resources
