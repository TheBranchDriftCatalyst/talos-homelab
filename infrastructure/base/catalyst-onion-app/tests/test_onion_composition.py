"""What the composition emits, and -- more importantly -- what it must never emit.

NO CLUSTER. Reads composition.yaml and asserts the shape of the embedded manifests.
"""
import re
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


def test_torrc_combine_patch_renders_subdir_and_hidden_service_port(resources):
    """test_torrc_keeps_the_daemon_from_becoming_a_proxy (above) reads the BASE torrc,
    which the CombineFromComposite patch below unconditionally OVERWRITES at apply time --
    the two copies just happen to agree today. That makes the base-reading test a green
    check that never ran against the thing that actually ships. Render the live patch
    template instead so a broken or removed patch shows up here.

    Go's fmt indexed verbs are 1-based and explicit every time: %[1]s, %[2]d, %[3]s.
    Python's %-operator has no equivalent, so translate each %[N]<verb> to str.format's
    0-based positional field {N-1} and render with str.format.
    """
    patch = next(p for p in resources["torrc"]["patches"] if p["type"] == "CombineFromComposite")
    variables = [v["fromFieldPath"] for v in patch["combine"]["variables"]]
    assert variables == ["spec.backend.service", "spec.backend.port", "spec.identity.subPath"]

    go_fmt = patch["combine"]["string"]["fmt"]
    py_fmt = re.sub(r"%\[(\d)\][sd]", lambda m: "{%d}" % (int(m.group(1)) - 1), go_fmt)
    rendered = py_fmt.format("ahmia-site", 8000, "onion")

    lines = rendered.splitlines()
    data_dir = next(l for l in lines if l.strip().startswith("DataDirectory")).split(None, 1)[1].strip()
    hs_dir = next(l for l in lines if l.strip().startswith("HiddenServiceDir")).split(None, 1)[1].strip()
    assert hs_dir != data_dir
    assert hs_dir.startswith(data_dir + "/"), "HiddenServiceDir must be strictly below DataDirectory"
    assert "HiddenServicePort 80 ahmia-site:8000" in rendered


@pytest.fixture(scope="module")
def pod_spec(resources):
    return resources["deployment"]["base"]["spec"]["forProvider"]["manifest"]["spec"]["template"]["spec"]


def test_init_container_name_is_load_bearing(pod_spec):
    """gluetun-catalog is not a description. The ProtonVPN operator finds the receipt by
    that exact name and reads its termination message as the catalog digest; rename it and
    the coverage card reads 'Unknown startup file' with no eligible-exit count."""
    assert [c["name"] for c in pod_spec["initContainers"]] == ["gluetun-catalog", "prepare-onion-dir"]


def test_tor_has_a_numeric_uid(pod_spec):
    """runAsNonRoot with no numeric runAsUser is refused outright for an image that names
    its user -- surfacing as CreateContainerConfigError, the same symptom a missing secret
    key gives, which is why the securityContext is the last place anyone looks."""
    tor = next(c for c in pod_spec["containers"] if c["name"] == "tor")
    assert tor["securityContext"]["runAsUser"] == 100
    assert pod_spec["securityContext"]["fsGroup"] == 101


def test_recreate_strategy(resources):
    """Two tor daemons publishing one identity key is the one thing that must never
    happen; RollingUpdate would briefly do exactly that."""
    dep = resources["deployment"]["base"]["spec"]["forProvider"]["manifest"]
    assert dep["spec"]["strategy"]["type"] == "Recreate"


def test_velero_annotation_is_not_optional(pod_spec, resources):
    """velero-weekly-full runs includedNamespaces ['*'] with defaultVolumesToFsBackup
    false, which IS the annotation-opt-in path, and node-agent runs on all five nodes. So
    this one annotation buys weekly backup of the identity volume with no schedule edit.
    An onion app the platform creates is one the platform backs up."""
    dep = resources["deployment"]["base"]["spec"]["forProvider"]["manifest"]
    ann = dep["spec"]["template"]["metadata"]["annotations"]
    assert ann["backup.velero.io/backup-volumes"] == "tor-data"


def test_images_are_digest_pinned(pod_spec):
    for c in pod_spec["containers"] + pod_spec["initContainers"]:
        assert "@sha256:" in c["image"], f"{c['name']} must be digest-pinned"


def test_volume_order_is_load_bearing(pod_spec):
    """The brief's base declared only 2 volumes while its containers mount 5 names, and
    its lone patch addressed volumes[2] -- an index that didn't exist. Fixed here: all 5
    volumes, in this exact order, because the patches below address them BY INDEX, not by
    name. Reorder this list without updating the patches and the wrong volume gets its
    claimName/configMap.name rewritten while the one that needed it is left on its
    PLACEHOLDER."""
    assert [v["name"] for v in pod_spec["volumes"]] == [
        "gluetun-servers", "catalog-input", "tor-data", "torrc", "onion-clients",
    ]


def test_volume_index_patches_target_the_matching_name(resources):
    """Companion to test_volume_order_is_load_bearing: pins the patches' toFieldPath
    indices to the volume names they must land on."""
    patches = resources["deployment"]["patches"]
    by_path = {p["toFieldPath"]: p for p in patches if p["type"] == "FromCompositeFieldPath"}
    base = "spec.forProvider.manifest.spec.template.spec.volumes"

    claim_patch = by_path[f"{base}[2].persistentVolumeClaim.claimName"]
    assert claim_patch["fromFieldPath"] == "spec.identity.claimName"

    torrc_patch = by_path[f"{base}[3].configMap.name"]
    assert torrc_patch["fromFieldPath"] == "metadata.name"
    assert torrc_patch["transforms"][0]["string"]["fmt"] == "%s-torrc"

    clients_patch = by_path[f"{base}[4].configMap.name"]
    assert clients_patch["fromFieldPath"] == "metadata.name"
    assert clients_patch["transforms"][0]["string"]["fmt"] == "%s-onion-clients"
