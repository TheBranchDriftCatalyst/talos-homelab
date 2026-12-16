"""What the composition emits, and -- more importantly -- what it must never emit.

NO CLUSTER. Reads composition.yaml and asserts the shape of the embedded manifests.
"""
import re
from pathlib import Path

import pytest
import yaml

_ROOT = next(p for p in Path(__file__).resolve().parents if (p / "pytest.ini").exists())
COMPOSITION = _ROOT / "infrastructure/base/catalyst-onion-app/composition.yaml"
XRD = _ROOT / "infrastructure/base/catalyst-onion-app/xrd.yaml"

pytestmark = pytest.mark.security_posture


@pytest.fixture(scope="module")
def comp():
    return yaml.safe_load(COMPOSITION.read_text())


@pytest.fixture(scope="module")
def resources(comp):
    step = next(s for s in comp["spec"]["pipeline"] if s["step"] == "patch-and-transform")
    return {r["name"]: r for r in step["input"]["resources"]}


@pytest.fixture(scope="module")
def xrd():
    return yaml.safe_load(XRD.read_text())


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


# ---- Task 5: the NetworkPolicy closing the gluetun control-API key disclosure -----------


def test_control_policy_is_plain_not_cilium(resources):
    """Plain networking.k8s.io/v1, never CiliumNetworkPolicy. Cilium endpointSelectors
    have matched NOTHING against the dotted app.kubernetes.io/name label in this cluster,
    and a policy that selects nothing is indistinguishable from one that works."""
    np = resources["control-policy"]["base"]["spec"]["forProvider"]["manifest"]
    assert np["apiVersion"] == "networking.k8s.io/v1"
    assert np["kind"] == "NetworkPolicy"


def test_control_policy_closes_the_gluetun_key_disclosure(resources):
    """With HTTP_CONTROL_SERVER_AUTH=false an unauthenticated GET /v1/vpn/settings returns
    the WireGuard private key in cleartext to ANY pod, and :8888 is an open anonymising
    proxy. RBAC cannot protect a value a process hands out over HTTP."""
    np = resources["control-policy"]["base"]["spec"]["forProvider"]["manifest"]
    ports = {p["port"] for r in np["spec"]["ingress"] for p in r["ports"]}
    assert ports == {8000, 8888}
    assert np["spec"]["policyTypes"] == ["Ingress"]


def test_gluetun_wireguard_key_is_wired_from_vpn_secret_ref(pod_spec):
    """Carried forward from Task 4: the XRD declares spec.vpn.secretRef required with no
    default, and nothing consumed it -- gluetun would render with no WIREGUARD_PRIVATE_KEY
    and could never authenticate to ProtonVPN. A composite that renders is not the same as
    a composite that works."""
    gluetun = next(c for c in pod_spec["containers"] if c["name"] == "gluetun")
    key_env = next(e for e in gluetun["env"] if e["name"] == "WIREGUARD_PRIVATE_KEY")
    assert "valueFrom" in key_env, "must come from secretKeyRef, never a literal value"
    assert "secretKeyRef" in key_env["valueFrom"]


def test_gluetun_wireguard_key_patches_come_from_vpn_secret_ref(resources):
    """Companion to the test above: pins the PATCH, not just the rendered base, so a patch
    that gets deleted (or never added) shows up here rather than only in a live cluster."""
    patches = resources["deployment"]["patches"]
    by_path = {p["toFieldPath"]: p for p in patches if p["type"] == "FromCompositeFieldPath"}

    gluetun_idx = None
    for i, c in enumerate(
        resources["deployment"]["base"]["spec"]["forProvider"]["manifest"]
        ["spec"]["template"]["spec"]["containers"]
    ):
        if c["name"] == "gluetun":
            gluetun_idx = i
    assert gluetun_idx is not None

    gluetun_env = (
        resources["deployment"]["base"]["spec"]["forProvider"]["manifest"]
        ["spec"]["template"]["spec"]["containers"][gluetun_idx]["env"]
    )
    key_idx = next(i for i, e in enumerate(gluetun_env) if e["name"] == "WIREGUARD_PRIVATE_KEY")
    env_base = (
        f"spec.forProvider.manifest.spec.template.spec.containers[{gluetun_idx}]"
        f".env[{key_idx}]"
    )
    name_patch = by_path[f"{env_base}.valueFrom.secretKeyRef.name"]
    key_patch = by_path[f"{env_base}.valueFrom.secretKeyRef.key"]
    assert name_patch["fromFieldPath"] == "spec.vpn.secretRef.name"
    assert key_patch["fromFieldPath"] == "spec.vpn.secretRef.key"


# ---- the general class of bug: a required field the composite never consumes ------------


def _required_leaf_paths(schema):
    """Recurse the XRD's required-field tree. An object field is expanded into its own
    children only when IT has a nested `required` list of its own (secretRef does; selector
    does not, since it's `additionalProperties` with no required sub-keys) -- otherwise the
    whole field is the unit a composition must consume."""
    def walk(props, required, prefix):
        leaves = []
        for field in required:
            node = props[field]
            path = f"{prefix}.{field}"
            if node.get("type") == "object" and "required" in node:
                leaves.extend(walk(node.get("properties", {}), node["required"], path))
            else:
                leaves.append(path)
        return leaves

    spec = schema["properties"]["spec"]
    return walk(spec["properties"], spec["required"], "spec")


def _xrd_schema(xrd):
    return xrd["spec"]["versions"][0]["schema"]["openAPIV3Schema"]


REQUIRED_LEAF_PATHS = _required_leaf_paths(_xrd_schema(yaml.safe_load(XRD.read_text())))

# KNOWN, TRACKED, NOT FIXED HERE -- not a silent carve-out. xrd.yaml documents
# spec.backend.selector as "Labels of the backend pods, for the ingress lockdown policy",
# but no such policy exists anywhere in this plan: Task 4's implementer flagged it
# (task-4-report.md), and the Task 5 ruling (progress.md) scoped the carried-forward fix to
# spec.vpn.secretRef only, deliberately leaving this one open rather than having Task 5
# guess at a per-instance pod-scoping design nobody specified. Shows as XFAIL, not PASS, so
# it stays visible until a real NetworkPolicy consumes it.
XFAIL_REQUIRED_FIELDS = {
    "spec.backend.selector": (
        "no ingress-lockdown NetworkPolicy for the backend pods exists in this plan yet "
        "(see task-4-report.md and the Task 5 ruling in progress.md) -- tracked, not "
        "guessed at here"
    ),
}


def _all_from_field_paths(resources):
    paths = []
    for r in resources.values():
        for p in r.get("patches", []):
            if p.get("type") == "FromCompositeFieldPath":
                paths.append(p["fromFieldPath"])
            elif p.get("type") == "CombineFromComposite":
                paths.extend(v["fromFieldPath"] for v in p["combine"]["variables"])
    return paths


@pytest.mark.parametrize("required_path", REQUIRED_LEAF_PATHS)
def test_every_required_spec_field_is_consumed_somewhere(required_path, resources, xrd):
    """The vpn.secretRef class of bug, generalised: the XRD can mark a field required with
    no default while nothing in the composition patches it anywhere, so the composite
    renders successfully and does nothing useful with that field. spec.vpn.secretRef shipped
    exactly this way through Task 4 (fixed above, in this same task). A field counts as
    consumed if some patch's fromFieldPath names it (a composition-time use), or if a CEL
    validation rule in the XRD itself references it (a validation-time use, e.g.
    clientAuth.mode gates the Authorized/Public CEL rules but is never itself patched into
    a manifest)."""
    if required_path in XFAIL_REQUIRED_FIELDS:
        pytest.xfail(XFAIL_REQUIRED_FIELDS[required_path])

    consumed = set(_all_from_field_paths(resources))
    schema = _xrd_schema(xrd)
    cel_rules = schema["properties"]["spec"].get("x-kubernetes-validations", [])
    cel_text = " ".join(rule["rule"] for rule in cel_rules)

    suffix = required_path[len("spec."):]
    assert required_path in consumed or f"self.{suffix}" in cel_text, (
        f"{required_path} is required with no default but is patched nowhere in the "
        "composition and referenced by no CEL rule -- a dead required field"
    )
