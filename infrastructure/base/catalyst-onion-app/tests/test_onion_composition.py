"""What the composition emits, and -- more importantly -- what it must never emit.

NO CLUSTER. Reads composition.yaml and asserts the shape of the embedded manifests.
"""
import posixpath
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


def _render_torrc(resources, service, port, sub_path):
    """Render the CombineFromComposite template the way Crossplane will.

    Go's fmt indexed verbs are 1-based and explicit every time: %[1]s, %[2]d, %[3]s.
    Python's %-operator has no equivalent, so translate each %[N]<verb> to str.format's
    0-based positional field {N-1} and render with str.format.
    """
    patch = next(p for p in resources["torrc"]["patches"] if p["type"] == "CombineFromComposite")
    variables = [v["fromFieldPath"] for v in patch["combine"]["variables"]]
    assert variables == ["spec.backend.service", "spec.backend.port", "spec.identity.subPath"]
    go_fmt = patch["combine"]["string"]["fmt"]
    py_fmt = re.sub(r"%\[(\d)\][sdv]", lambda m: "{%d}" % (int(m.group(1)) - 1), go_fmt)
    return py_fmt.format(service, port, sub_path)


def _directive(rendered, key):
    line = next(l for l in rendered.splitlines() if l.strip().startswith(key + " "))
    return line.split(None, 1)[1].strip()


def test_torrc_combine_patch_renders_subdir_and_hidden_service_port(resources):
    """test_torrc_keeps_the_daemon_from_becoming_a_proxy (above) reads the BASE torrc,
    which the CombineFromComposite patch below unconditionally OVERWRITES at apply time --
    the two copies just happen to agree today. That makes the base-reading test a green
    check that never ran against the thing that actually ships. Render the live patch
    template instead so a broken or removed patch shows up here.
    """
    rendered = _render_torrc(resources, "ahmia-site", 8000, "onion")
    data_dir = _directive(rendered, "DataDirectory")
    hs_dir = _directive(rendered, "HiddenServiceDir")
    assert hs_dir != data_dir
    assert hs_dir.startswith(data_dir + "/"), "HiddenServiceDir must be strictly below DataDirectory"
    assert "HiddenServicePort 80 ahmia-site:8000" in rendered


def test_the_port_verb_survives_crossplanes_number_type(resources):
    """MEASURED ON A LIVE CLAIM, and invisible to every offline render in this file.
    Crossplane hands the function its composite over a protobuf Struct, whose only numeric
    type is double, so spec.backend.port -- an `integer` in the XRD -- arrives as a
    float64. Go's %d on a float64 does not convert; it writes the error string into the
    value, and the ConfigMap the cluster actually held read

        HiddenServicePort 80 onion-smoke-backend:%!d(float64=8080)

    which tor cannot parse. Python's str.format converts happily, so rendering the
    template here proves nothing about the verb -- the verb itself is the assertion."""
    patch = next(p for p in resources["torrc"]["patches"] if p["type"] == "CombineFromComposite")
    go_fmt = patch["combine"]["string"]["fmt"]
    port_var = patch["combine"]["variables"].index({"fromFieldPath": "spec.backend.port"}) + 1
    verbs = dict(re.findall(r"%\[(\d)\](\w)", go_fmt))
    assert verbs[str(port_var)] == "v", (
        f"spec.backend.port is rendered with %[{port_var}]{verbs[str(port_var)]}; "
        "%d writes %!d(float64=...) into the torrc"
    )


def test_the_torrc_template_carries_no_stray_format_verbs(resources):
    """`fmt:` is a BLOCK SCALAR handed verbatim to Go's Sprintf -- a `#` line inside it is
    not a YAML comment, it is torrc text, and its `%` characters are format verbs. An
    explanatory comment placed there rendered as

        # ... Go's %!d(string=onion) renders the error string %!!(MISSING)d(float64=8080)

    in the live ConfigMap. The drift test above strips `#` lines before comparing, so it
    passed over exactly this. Every `%` in the template must open an INDEXED verb: Go
    resumes unindexed verbs from the argument after the last indexed one, so a single bare
    %d both mangles itself and can consume an argument a later verb needed."""
    patch = next(p for p in resources["torrc"]["patches"] if p["type"] == "CombineFromComposite")
    go_fmt = patch["combine"]["string"]["fmt"]
    assert "#" not in go_fmt, (
        "a `#` line inside fmt: is torrc text, not a comment -- put it above `string:`"
    )
    stray = re.findall(r"%(?!\[\d\][a-z])(.{0,12})", go_fmt)
    assert not stray, f"unindexed or malformed format verb(s) in the template: {stray}"
    n_verbs = len(re.findall(r"%\[\d\][a-z]", go_fmt))
    assert n_verbs == len(patch["combine"]["variables"]), (
        f"{n_verbs} verbs for {len(patch['combine']['variables'])} variables"
    )


# The directives whose ABSENCE has no runtime symptom: tor starts happily without any of
# them and the service looks fine. Asserted against the RENDERED patch, because that is
# the text that reaches /etc/tor/torrc -- the base-reading assertions above are overwritten
# by this patch at apply time, so deleting `SocksPort 0` from the fmt left the whole
# offline suite green while shipping an open SOCKS proxy in the pod.
_REQUIRED_TORRC_DIRECTIVES = [
    ("SocksPort", "0"),                          # or the daemon proxies anything in the pod
    ("HiddenServiceVersion", "3"),               # v2 onions are unroutable and removed
    ("HiddenServiceEnableIntroDoSDefense", "1"),  # the only intro-point rate limit there is
    ("Log", "notice stdout"),                    # no stdout log = nothing for Alloy to ship
]


@pytest.mark.parametrize("directive,value", _REQUIRED_TORRC_DIRECTIVES)
def test_rendered_torrc_keeps_every_refusal(directive, value, resources):
    """The spec lists each of these under its refusals, and every one of them is in BOTH
    the base torrc and the patch fmt -- so the base-reading test passes whichever copy is
    broken. This reads only the rendered patch."""
    rendered = _render_torrc(resources, "ahmia-site", 8000, "onion")
    assert _directive(rendered, directive) == value


def test_rendered_torrc_and_base_torrc_do_not_drift(resources):
    """Two copies of the same torrc exist (the base, and the patch fmt that overwrites it),
    and only one of them ships. Pin them to the same directive set at the default subPath
    so a change to either alone is visible here rather than at tor's startup."""
    base = resources["torrc"]["base"]["spec"]["forProvider"]["manifest"]["data"]["torrc"]
    rendered = _render_torrc(resources, "BACKEND_SERVICE", "BACKEND_PORT", "onion")

    def directives(text):
        return [l.strip() for l in text.splitlines()
                if l.strip() and not l.strip().startswith("#")]

    assert directives(base) == directives(rendered)


# subPath is interpolated straight into HiddenServiceDir, so the only thing standing
# between a claim and a HiddenServiceDir pointing at the root-owned NFS mount is the XRD
# pattern. Each case names the directory it would actually land on.
_TRAVERSAL_SUBPATHS = [
    ("..", "/var/lib/tor"),        # the NFS MOUNT ROOT -- root-owned, "not owned by this
                                   # user (tor, 100) but by root (0)", the exact failure
                                   # the field's own description warns about
    ("", "/var/lib/tor/data"),     # the DataDirectory itself, which tor also refuses
    (".", "/var/lib/tor/data"),
    ("../..", "/var/lib"),
]


@pytest.mark.parametrize("sub_path,lands_on", _TRAVERSAL_SUBPATHS)
def test_traversal_subpath_is_blocked_by_the_xrd_pattern(sub_path, lands_on, resources, xrd):
    """Two halves, and the test is only meaningful with both: that the value WOULD do real
    harm if accepted (rendered here), and that the schema refuses it (the pattern). subPath
    shipped with maxLength and no pattern while claimName and backend.service both had one,
    so every one of these was admissible."""
    rendered = _render_torrc(resources, "svc", 80, sub_path)
    data_dir = _directive(rendered, "DataDirectory")
    hs_dir = _directive(rendered, "HiddenServiceDir")
    assert posixpath.normpath(hs_dir) == lands_on
    # The harm, stated as the filesystem sees it: once the path is resolved,
    # HiddenServiceDir is no longer INSIDE DataDirectory -- so the 0700 subdirectory the
    # init container creates and owns is not the directory tor opens.
    assert not lands_on.startswith(data_dir + "/"), (
        "this case is supposed to escape DataDirectory; if it resolves to a directory "
        "below it, the test is asserting nothing"
    )

    sub = (_xrd_schema(xrd)["properties"]["spec"]["properties"]["identity"]
           ["properties"]["subPath"])
    assert re.fullmatch(sub["pattern"], sub_path) is None, (
        f"subPath {sub_path!r} is admitted by the XRD and renders HiddenServiceDir "
        f"{hs_dir} -> {lands_on}"
    )


@pytest.mark.parametrize("sub_path", ["onion", "onion2", "a", "my-onion-dir"])
def test_ordinary_subpaths_are_still_accepted_and_render_a_child(sub_path, resources, xrd):
    """Companion to the traversal cases: the pattern must not be so tight that the field
    is unusable, and `onion` in particular is its own default."""
    sub = (_xrd_schema(xrd)["properties"]["spec"]["properties"]["identity"]
           ["properties"]["subPath"])
    assert re.fullmatch(sub["pattern"], sub_path), f"{sub_path!r} must still be accepted"
    rendered = _render_torrc(resources, "svc", 80, sub_path)
    assert _directive(rendered, "HiddenServiceDir") == f"/var/lib/tor/data/{sub_path}"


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


# ---- the fix wave: the composed objects must actually be creatable ----------------------
#
# Every assertion below reads the thing itself rather than a proxy for it. The five
# Criticals this section covers all passed a green suite because the assertion that
# covered them checked something adjacent: dict-key presence for the client-auth gate,
# ports for a policy's blast radius, kind-of-wrapper for object creation.

_INSTANCE_LABEL = "catalyst.io/onion-app"


def _patches_from(resources, resource_name, field_path):
    """Every FromCompositeFieldPath patch on `resource_name` whose fromFieldPath is
    `field_path`, keyed by the toFieldPath it writes."""
    return {p["toFieldPath"]: p for p in resources[resource_name]["patches"]
            if p.get("type") == "FromCompositeFieldPath" and p["fromFieldPath"] == field_path}


def test_deployment_declares_a_selector_matching_its_pod_template(resources):
    """spec.selector is REQUIRED on a Deployment and does not default. Without it the API
    server rejects the whole object -- "spec.selector: Required value" plus "`selector`
    does not match template `labels`: null" -- so the Object wrapper exists, reports
    kind: Deployment, and NO Deployment is ever created. The live gate read the wrapper's
    kind and went green over three composed objects out of four.

    Asserts the invariant the API server enforces: selector.matchLabels must be a subset
    of the pod template's labels, and both must be non-empty."""
    dep = resources["deployment"]["base"]["spec"]["forProvider"]["manifest"]
    selector = dep["spec"]["selector"]["matchLabels"]
    template_labels = dep["spec"]["template"]["metadata"]["labels"]

    assert selector, "an empty selector matches every pod in the namespace"
    assert template_labels, "pod template labels must exist or the selector cannot match"
    assert set(selector) <= set(template_labels), (
        "selector keys absent from the template: the API server rejects this outright"
    )
    for key, value in selector.items():
        assert template_labels[key] == value, f"{key} differs between selector and template"
    assert _INSTANCE_LABEL in selector, "the selector must be the per-instance label"


def test_the_instance_label_is_patched_from_the_xr_name_everywhere_it_is_selected(resources):
    """The base carries PLACEHOLDER in three places; a patch that never landed would leave
    all instances sharing the literal string PLACEHOLDER, so two claims in one namespace
    would each select the other's pod. Pins all three patches to metadata.name."""
    dep_base = "spec.forProvider.manifest.spec"
    dep_patches = _patches_from(resources, "deployment", "metadata.name")
    assert f'{dep_base}.selector.matchLabels["{_INSTANCE_LABEL}"]' in dep_patches
    assert f'{dep_base}.template.metadata.labels["{_INSTANCE_LABEL}"]' in dep_patches

    np_patches = _patches_from(resources, "control-policy", "metadata.name")
    assert (f'spec.forProvider.manifest.spec.podSelector.matchLabels["{_INSTANCE_LABEL}"]'
            in np_patches)


def test_the_instance_label_is_not_a_shared_key(resources):
    """app.kubernetes.io/name is set on the pod template for log/metric pipelines but must
    never be SELECTED on: the hand-written tor-onion-site in the same namespace uses that
    key, and a per-instance selector that can reach another controller's pods is a
    cross-workload NetworkPolicy and a cross-workload Deployment selector at once."""
    dep = resources["deployment"]["base"]["spec"]["forProvider"]["manifest"]
    np = resources["control-policy"]["base"]["spec"]["forProvider"]["manifest"]
    assert "app.kubernetes.io/name" not in dep["spec"]["selector"]["matchLabels"]
    assert "app.kubernetes.io/name" not in np["spec"]["podSelector"]["matchLabels"]


def test_control_policy_is_scoped_to_this_instances_pod_only(resources):
    """THE BLAST RADIUS, not the ports. An absent podSelector is not "no filter": per
    kubectl explain it "defaults to an empty selector... matches all pods in the policy's
    namespace", so this policy ingress-isolated EVERY pod in the claim's namespace --
    including the backend Service's own pods, which are there by design -- and allowed
    them nothing but vpn-gateway on 8000/8888. The existing test asserted ports and
    policyTypes; neither test file mentioned podSelector at all."""
    np = resources["control-policy"]["base"]["spec"]["forProvider"]["manifest"]
    dep = resources["deployment"]["base"]["spec"]["forProvider"]["manifest"]

    assert "podSelector" in np["spec"], "an absent podSelector selects the whole namespace"
    pod_selector = np["spec"]["podSelector"].get("matchLabels")
    assert pod_selector, "an empty podSelector ({}) selects the whole namespace"
    assert pod_selector == dep["spec"]["selector"]["matchLabels"], (
        "the policy must select exactly the pods this composite owns -- no more "
        "(the namespace) and no fewer (nothing at all)"
    )


# ---- C4: the client-auth gate has to reach the disk -------------------------------------


def _client_slot_patches(resources):
    out = {}
    for p in resources["onion-clients"]["patches"]:
        if p.get("type") != "FromCompositeFieldPath":
            continue
        m = re.fullmatch(r"spec\.clientAuth\.clients\[(\d+)\]\.publicKey", p["fromFieldPath"])
        if m:
            out[int(m.group(1))] = p
    return out


def test_every_declared_client_slot_is_rendered_into_the_configmap(resources, xrd):
    """mode: Authorized rendered BYTE-IDENTICAL objects to mode: Public. The operator is
    forced by the CEL rule to supply real x25519 public keys -- which reads as proof the
    gate is enforced -- and tor found an empty authorized_clients/ and published a
    descriptor any client can decrypt. The old test asserted only that the ConfigMap
    resource exists by name.

    Asserts the thing itself: one patch per clients[] index the XRD can hold, each landing
    on its own ConfigMap data key."""
    clients = (_xrd_schema(xrd)["properties"]["spec"]["properties"]["clientAuth"]
               ["properties"]["clients"])
    max_items = clients["maxItems"]

    slots = _client_slot_patches(resources)
    assert set(slots) == set(range(max_items)), (
        f"clients accepts {max_items} entries but only indices {sorted(slots)} are "
        "patched -- the rest would be silently dropped, which is the same public onion"
    )

    keys = [p["toFieldPath"] for p in slots.values()]
    assert len(set(keys)) == len(keys), "two slots writing one key would overwrite"
    for i, p in slots.items():
        assert p["toFieldPath"] == f'spec.forProvider.manifest.data["client-{i:02d}.auth"]'
        assert p["toFieldPath"].endswith('.auth"]'), (
            "tor reads *.auth and nothing else in authorized_clients/"
        )


def test_client_public_key_is_written_verbatim(resources):
    """spec.clientAuth.clients[].publicKey already matches ^descriptor:x25519:[A-Z2-7]{52}$
    -- the prefix tor wants is in the value. A transform prefixing it again would write
    descriptor:x25519:descriptor:x25519:... and tor rejects the file, leaving an
    authorized_clients/ that is populated and useless: public onion, with evidence of a
    gate."""
    for i, p in _client_slot_patches(resources).items():
        assert "transforms" not in p, f"slot {i} transforms the key instead of copying it"


def test_client_slots_are_optional_so_public_renders_an_empty_configmap(resources):
    """Public mode (and any claim with fewer than 20 clients) must leave the unused keys
    ABSENT, not present-and-placeholder: a bogus .auth file is a client tor cannot parse.
    FromCompositeFieldPath's default policy skips a NotFound source, so the guard here is
    that nobody pinned the policy to Required and nobody put placeholder keys in the base."""
    base = resources["onion-clients"]["base"]["spec"]["forProvider"]["manifest"]
    assert base["data"] == {}, "the base must carry no key; slots are added per client"
    for i, p in _client_slot_patches(resources).items():
        policy = p.get("policy", {}).get("fromFieldPath", "Optional")
        assert policy == "Optional", (
            f"slot {i} is Required: a claim with fewer clients would fail to render at all"
        )


# ---- C5 / I5: gluetun must be able to build the tunnel the XRD calls mandatory -----------


@pytest.fixture(scope="module")
def gluetun(pod_spec):
    return next(c for c in pod_spec["containers"] if c["name"] == "gluetun")


def test_gluetun_provider_is_protonvpn_not_custom(gluetun):
    """VPN_SERVICE_PROVIDER=custom is not a neutral placeholder. custom + wireguard
    REQUIRES VPN_ENDPOINT_IP, VPN_ENDPOINT_PORT, WIREGUARD_PUBLIC_KEY and
    WIREGUARD_ADDRESSES -- none of which this XRD can express -- and it bypasses the
    servers.json catalog the gluetun-catalog init container exists to stage. The tunnel
    the XRD documents as MANDATORY could never come up. Every other gluetun consumer in
    this repo uses protonvpn."""
    env = {e["name"]: e.get("value") for e in gluetun["env"]}
    assert env["VPN_SERVICE_PROVIDER"] == "protonvpn"


@pytest.mark.parametrize("custom_only_var", ["VPN_ENDPOINT_IP", "VPN_ENDPOINT_PORT",
                                             "WIREGUARD_PUBLIC_KEY", "WIREGUARD_ADDRESSES"])
def test_no_half_configured_custom_provider(custom_only_var, gluetun):
    """The inverse guard: if someone restores VPN_SERVICE_PROVIDER=custom, these four are
    what it needs. Their presence alongside protonvpn is equally wrong -- it means the
    provider was changed and the settings left behind, or vice versa."""
    env = {e["name"] for e in gluetun["env"]}
    is_custom = any(e.get("name") == "VPN_SERVICE_PROVIDER" and e.get("value") == "custom"
                    for e in gluetun["env"])
    assert (custom_only_var in env) == is_custom, (
        f"{custom_only_var} is a custom-provider-only setting; it must be present if and "
        "only if VPN_SERVICE_PROVIDER is custom"
    )


# The reference calls all three MANDATORY (tor-onion-site/deployment.yaml:193-205): without
# them protonvpn-cert-manager reports "gluetun is not running; nothing to probe" over a
# tunnel that is up and carrying traffic.
_CONTROL_SERVER_ENVS = {
    "HTTP_CONTROL_SERVER_ADDRESS": "0.0.0.0:8000",
    "HTTP_CONTROL_SERVER_AUTH": "false",
    "HTTP_CONTROL_SERVER_AUTH_DEFAULT_ROLE": '{"auth":"none"}',
}


@pytest.mark.parametrize("name,value", sorted(_CONTROL_SERVER_ENVS.items()))
def test_gluetun_control_server_is_reachable_by_the_operator(name, value, gluetun):
    """0.0.0.0 because the operator probes from another pod, not from loopback; auth off
    because newer gluetun requires auth by default and the operator sends none, so it gets
    401 and reports the tunnel as absent."""
    env = {e["name"]: e.get("value") for e in gluetun["env"]}
    assert env.get(name) == value


def test_gluetun_exposes_the_named_control_port(gluetun):
    """The name and the number both matter, and to the operator rather than to gluetun:
    protonvpn-cert-manager finds the tunnel through the named port. Dropping it gives the
    same amber row as dropping the three envs above. Copied from
    tor-onion-site/deployment.yaml:214-217."""
    ports = {p["name"]: p for p in gluetun.get("ports", [])}
    assert "control" in ports, "the operator finds the tunnel by this port's NAME"
    assert ports["control"]["containerPort"] == 8000
    assert ports["control"]["protocol"] == "TCP"


def test_the_policy_admits_the_operator_on_exactly_the_ports_gluetun_listens_on(resources, gluetun):
    """Ties the two halves together: the NetworkPolicy's allowed ports and the ports
    gluetun actually opens (FIREWALL_INPUT_PORTS) must be the same set, or the policy
    either blocks the probe or leaves a port open to the namespace."""
    np = resources["control-policy"]["base"]["spec"]["forProvider"]["manifest"]
    allowed = {p["port"] for r in np["spec"]["ingress"] for p in r["ports"]}
    env = {e["name"]: e.get("value") for e in gluetun["env"]}
    firewalled = {int(p) for p in env["FIREWALL_INPUT_PORTS"].split(",")}
    assert allowed == firewalled


# ---- I3 / I4: the init containers ------------------------------------------------------


@pytest.fixture(scope="module")
def init_containers(pod_spec):
    return {c["name"]: c for c in pod_spec["initContainers"]}


def test_catalog_receipt_is_the_digest_not_a_sentence(init_containers):
    """The operator reads this init container's TERMINATION MESSAGE as the catalog's
    sha256 (internal/catalog/gluetun.go, Receipt) -- the file IS the mechanism, not a log.
    A literal string is accepted and then displayed as the digest, so the coverage card
    shows a receipt identifying nothing. busybox has sha256sum; the reference does exactly
    this at tor-onion-site/deployment.yaml:59."""
    script = "\n".join(init_containers["gluetun-catalog"]["args"])
    assert "/dev/termination-log" in script
    receipt = next(l for l in script.splitlines() if "/dev/termination-log" in l
                   and ">" in l)
    assert "sha256sum" in receipt, f"the receipt is not a digest: {receipt.strip()!r}"
    assert "echo" not in receipt, f"the receipt is a literal string: {receipt.strip()!r}"


def test_prepare_onion_dir_follows_the_patched_subpath(init_containers, resources):
    """prepare-onion-dir hardcoded `onion` while torrc pointed at $D/<subPath>. Any
    non-default subPath decoupled them -- and now that the client keys are actually
    rendered, that silently puts them where tor never looks: a populated
    authorized_clients/ beside an empty one tor reads, i.e. a public onion with evidence
    of a gate. ONE source of truth."""
    script = "\n".join(init_containers["prepare-onion-dir"]["args"])
    # COMMENTS STRIPPED. A comment may legitimately quote a path tor printed; only the
    # executable lines can actually hardcode one.
    code = "\n".join(l for l in script.splitlines() if not l.strip().startswith("#"))
    assert "$ONION_SUBPATH" in code, "the subdirectory must come from the claim"
    assert "/onion" not in code, "a hardcoded subdirectory decouples this from torrc"

    env = init_containers["prepare-onion-dir"]["env"]
    assert [e["name"] for e in env] == ["ONION_SUBPATH"]

    idx = [c["name"] for c in resources["deployment"]["base"]["spec"]["forProvider"]
           ["manifest"]["spec"]["template"]["spec"]["initContainers"]].index("prepare-onion-dir")
    patches = _patches_from(resources, "deployment", "spec.identity.subPath")
    assert (f"spec.forProvider.manifest.spec.template.spec.initContainers[{idx}].env[0].value"
            in patches), "ONION_SUBPATH is never patched -- every claim would get PLACEHOLDER"


def test_copying_client_keys_cannot_fail_silently(init_containers):
    """`cp /clients/*.auth ... 2>/dev/null || true` turns a failed copy under
    mode=Authorized into an empty authorized_clients/, which is a PUBLIC onion -- silently,
    with the manifest still claiming otherwise. The one failure this abstraction exists to
    prevent must not be swallowed by the script that stages it."""
    container = init_containers["prepare-onion-dir"]
    script = "\n".join(container["args"])
    cp_lines = [l for l in script.splitlines() if l.strip().startswith("cp ")]
    assert cp_lines, "nothing copies the client keys at all"
    for line in cp_lines:
        assert "|| true" not in line, f"a swallowed cp failure is a public onion: {line.strip()!r}"
        assert "2>/dev/null" not in line, f"a hidden cp error is a public onion: {line.strip()!r}"
    assert "-e" in "".join(container["command"]), (
        "without sh -e a failed cp does not abort the pod"
    )


# ---- I7: the emitted kind set, pinned OFFLINE -------------------------------------------


def test_the_composition_emits_exactly_this_resource_set(comp, resources):
    """test_composition_never_emits is a BLACKLIST of five kinds; a fifth composed resource
    of any other kind -- a Service, an Ingress, a ServiceAccount -- passes it, and the
    whitelist that would catch it existed only in the live suite behind --live. Pins the
    exact set, offline, together with the pipeline shape it is rendered by."""
    assert [s["step"] for s in comp["spec"]["pipeline"]] == ["patch-and-transform"]
    assert set(resources) == {"torrc", "onion-clients", "deployment", "control-policy"}
    kinds = sorted(r["base"]["spec"]["forProvider"]["manifest"]["kind"]
                   for r in resources.values())
    assert kinds == ["ConfigMap", "ConfigMap", "Deployment", "NetworkPolicy"]
