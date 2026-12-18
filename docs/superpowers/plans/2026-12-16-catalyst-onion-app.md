# CatalystOnionApp Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Ship a reusable `CatalystOnionApp` Crossplane composite that turns any in-cluster Service into a Tor hidden service, so the six silent traps involved are solved once instead of per-app.

**Architecture:** An `apiextensions.crossplane.io/v2` XRD plus a `Composition` in pipeline mode, following `infrastructure/base/catalyst-websecure-ingress/` exactly. **The composite owns its own pod and targets a Service — there is no sidecar mode**, because a Composition emits whole objects and cannot inject a container into another controller's Deployment, and doing it with a Kyverno mutate would mean invisible container injection into an application's pod. Ahmia's hand-written tor sidecar stays in its own repo along with the correlation trade it accepted. The consequence is that one claim costs one ProtonVPN key, and one key is one live session. The composite emits four objects — a torrc ConfigMap, an authorized-clients ConfigMap, a Deployment (gluetun + tor), and a NetworkPolicy — and deliberately owns neither the identity PVC nor anything the ProtonVPN operator owns. Validation is offline pytest that reads the YAML, matching the sibling component's test convention.

**Tech Stack:** Crossplane v2 XRD/Composition, `function-patch-and-transform`, `provider-kubernetes` namespaced `Object`s, Flux Kustomization, pytest + PyYAML.

**Spec:** `docs/superpowers/specs/2026-12-16-catalyst-onion-app.md`

## Global Constraints

- XRD is `apiextensions.crossplane.io/v2`, `kind: CompositeResourceDefinition`, group `net.catalyst.io`, `scope: Namespaced`, version `v1alpha1`, `defaultCompositionRef.name: catalyst-onion-app`.
- Composition is `apiextensions.crossplane.io/v1`, `mode: Pipeline`, step function `function-patch-and-transform`.
- Every composed resource is wrapped in a **namespaced** `kubernetes.m.crossplane.io/v1alpha1` `Object`.
- Every composed object carries labels `catalyst.io/composition: catalyst-onion-app` and `catalyst.io/managed-by: crossplane`.
- Image pins, verbatim — never a floating tag:
  - `docker.io/osminogin/tor-simple:0.4.9.18@sha256:66ef601cad46f8058aaf5f5ce99844bf3ac02754696d283a71cb3e3b7caaad3d`
  - `qmcgaw/gluetun:v3.41.3@sha256:fa19cc76b2af13d57a8d3dc3066f2ada061b1c761b8aecf989b3877c0486e027`
  - `busybox:1.38.0@sha256:a46257e06c82ad85242d0d38077d0a52d9896389ca60a1a59d3463db586e5fa4`
- tor runs as uid `100`; the pod sets `fsGroup: 101`. Never `runAsNonRoot` without a numeric `runAsUser`.
- `kustomization.yaml` `resources:` lists are hand-maintained and **not globbed**. A file without a line in one is inert and silent.
- Tests are offline pytest — no cluster, no kubectl — placed in `infrastructure/base/catalyst-onion-app/tests/`, discovering the repo root via the `pytest.ini` marker, exactly as `catalyst-websecure-ingress/tests/test_nav_taxonomy_drift.py` does.
- Run tests with `python3 -m pytest <path> -v` from the repo root.
- Commit messages: conventional-commit prefix, no AI/assistant attribution (enforced by a git hook).

---

### Task 1: XRD skeleton and the fields that must not exist

**Files:**
- Create: `infrastructure/base/catalyst-onion-app/xrd.yaml`
- Create: `infrastructure/base/catalyst-onion-app/tests/test_onion_xrd_contract.py`

**Interfaces:**
- Consumes: nothing.
- Produces: XRD `catalystonionapps.net.catalyst.io`, kind `CatalystOnionApp`, with `spec` properties `backend`, `identity`, `vpn`, `clientAuth` and required list `[backend, identity, vpn, clientAuth]`.

- [ ] **Step 1: Write the failing test**

```python
"""The CatalystOnionApp XRD contract: the shape, and the fields that must NOT exist.

NO CLUSTER, NO KUBECTL. Pure file reading, so it runs anywhere and always.

Most of this file asserts ABSENCE, which is unusual and deliberate. The spec's hardest
decisions are all refusals -- no onionAddress, no regenerate, no vpn:false -- and a refusal
has no runtime symptom when it quietly stops being true. A field added later with good
intentions is exactly how an abstraction grows a way to irreversibly destroy an identity.
"""
from pathlib import Path

import pytest
import yaml

_ROOT = next(p for p in Path(__file__).resolve().parents if (p / "pytest.ini").exists())
XRD = _ROOT / "infrastructure/base/catalyst-onion-app/xrd.yaml"

pytestmark = pytest.mark.security_posture


@pytest.fixture(scope="module")
def xrd():
    return yaml.safe_load(XRD.read_text())


@pytest.fixture(scope="module")
def spec_props(xrd):
    versions = xrd["spec"]["versions"]
    assert len(versions) == 1, "exactly one served version in v1alpha1"
    schema = versions[0]["schema"]["openAPIV3Schema"]
    return schema["properties"]["spec"]["properties"]


def test_xrd_identity(xrd):
    assert xrd["apiVersion"] == "apiextensions.crossplane.io/v2"
    assert xrd["kind"] == "CompositeResourceDefinition"
    assert xrd["metadata"]["name"] == "catalystonionapps.net.catalyst.io"
    assert xrd["spec"]["group"] == "net.catalyst.io"
    assert xrd["spec"]["scope"] == "Namespaced"
    assert xrd["spec"]["names"]["kind"] == "CatalystOnionApp"
    assert xrd["spec"]["defaultCompositionRef"]["name"] == "catalyst-onion-app"


def test_every_top_level_block_is_required(xrd, spec_props):
    """clientAuth in particular: an empty authorized_clients/ makes tor publish a
    descriptor ANY client can decrypt, so the service becomes public SILENTLY. The
    public-or-private choice has to be written down, never defaulted."""
    required = xrd["spec"]["versions"][0]["schema"]["openAPIV3Schema"]["properties"]["spec"]["required"]
    assert set(required) == {"backend", "identity", "vpn", "clientAuth"}
    assert set(spec_props) == {"backend", "identity", "vpn", "clientAuth"}


def test_identity_claim_name_has_no_default(spec_props):
    """The PVC holds the only unrecoverable object in the graph. The consumer must name
    it, so the composition can never be the thing that creates or deletes it."""
    identity = spec_props["identity"]
    assert "claimName" in identity["required"]
    assert "default" not in identity["properties"]["claimName"]


@pytest.mark.parametrize(
    "forbidden",
    ["onionAddress", "hostname", "regenerate", "rotate", "reset",
     "storageClassName", "storage", "accessModes", "vpnConsumer", "runAsUser", "fsGroup"],
)
def test_forbidden_field_absent_anywhere_in_spec(forbidden, spec_props):
    """Each of these is a way to lose or lie about the .onion address, or to let a
    namespaced claim reach something cluster-scoped. See the spec's absence table."""
    blob = yaml.safe_dump(spec_props)
    assert f"{forbidden}:" not in blob, f"{forbidden} must not be settable"
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python3 -m pytest infrastructure/base/catalyst-onion-app/tests/test_onion_xrd_contract.py -v`
Expected: FAIL — collection error, `FileNotFoundError` on `xrd.yaml`.

- [ ] **Step 3: Write the XRD**

```yaml
---
# A Tor hidden service in front of any in-cluster Service.
#
# WHAT THIS DOES NOT OWN, and why it is the most important thing here: the identity PVC.
# The .onion address is DERIVED from hs_ed25519_secret_key and cannot be reissued. Every
# other object this composite emits is disposable at ~60s of downtime. Adoption of a
# hand-written object by provider-kubernetes is unproven anywhere in this repo, and the
# provider defaults to a Delete-capable management policy -- so the one unrecoverable
# object stays with the consumer. spec.identity.claimName is required with no default.
apiVersion: apiextensions.crossplane.io/v2
kind: CompositeResourceDefinition
metadata:
  name: catalystonionapps.net.catalyst.io
spec:
  group: net.catalyst.io
  scope: Namespaced
  names:
    kind: CatalystOnionApp
    plural: catalystonionapps
  defaultCompositionRef:
    name: catalyst-onion-app
  versions:
    - name: v1alpha1
      served: true
      referenceable: true
      schema:
        openAPIV3Schema:
          type: object
          properties:
            spec:
              type: object
              required: [backend, identity, vpn, clientAuth]
              properties:
                backend:
                  type: object
                  required: [service, port, selector]
                  description: >-
                    The Service this onion fronts. A Service, never localhost: the tor
                    daemon runs in its own pod, because a Composition emits whole objects
                    and cannot inject a container into another controller's Deployment.
                  properties:
                    service:
                      type: string
                      maxLength: 253
                      pattern: '^[a-z0-9]([a-z0-9-]*[a-z0-9])?$'
                    port:
                      type: integer
                      minimum: 1
                      maximum: 65535
                    selector:
                      type: object
                      additionalProperties: {type: string}
                      description: Labels of the backend pods, for the ingress lockdown policy.
                identity:
                  type: object
                  required: [claimName]
                  description: >-
                    The PVC holding the hidden-service identity. REQUIRED with no default:
                    this composite deliberately never creates, adopts or deletes it.
                  properties:
                    claimName:
                      type: string
                      maxLength: 253
                      pattern: '^[a-z0-9]([a-z0-9-]*[a-z0-9])?$'
                    subPath:
                      type: string
                      default: onion
                      maxLength: 63
                      description: >-
                        HiddenServiceDir, as a CHILD of the mount. Never the mount root --
                        the NFS provisioner creates that owned by root and fsGroup grants
                        access without ownership, so tor refuses to start with "not owned
                        by this user (tor, 100) but by root (0)".
                vpn:
                  type: object
                  required: [secretRef]
                  description: >-
                    REQUIRED, and there is no way to opt out. Measured on this network: 3 of
                    4 Tor directory authorities are unreachable from a pod with no tunnel
                    while 4 of 4 ordinary hosts succeed, and tor then sits at "Bootstrapped
                    5% (conn)" with NO error logged. An onion app without a tunnel is one
                    that silently never publishes.
                  properties:
                    secretRef:
                      type: object
                      required: [name, key]
                      description: >-
                        An EXISTING key minted by a VPNConsumer. This composite never mints
                        one: a ProtonVPN key is one live session, so a second holder
                        silently steals another workload's tunnel.
                      properties:
                        name: {type: string, maxLength: 253}
                        key: {type: string, maxLength: 253}
                    controlPort:
                      type: integer
                      default: 8000
                      minimum: 1
                      maximum: 65535
                clientAuth:
                  type: object
                  required: [mode]
                  description: >-
                    REQUIRED with no default. An empty authorized_clients/ makes tor publish
                    a descriptor any client can decrypt, so the service becomes public
                    SILENTLY -- the choice has to be written down.
                  properties:
                    mode:
                      type: string
                      enum: [Public, Authorized]
                    clients:
                      type: array
                      maxItems: 20
                      items:
                        type: object
                        required: [name, publicKey]
                        properties:
                          name:
                            type: string
                            maxLength: 63
                            pattern: '^[a-z0-9]([a-z0-9-]*[a-z0-9])?$'
                          publicKey:
                            type: string
                            maxLength: 80
                            pattern: '^descriptor:x25519:[A-Z2-7]{52}$'
                            description: >-
                              PUBLIC half only, committed deliberately the way an
                              authorized_keys entry is. Private halves are generated on the
                              operator machine -- no image in this stack carries openssl or
                              base32 (measured), and an earlier attempt to generate in an
                              initContainer CrashLooped a live site for twenty minutes.
```

- [ ] **Step 4: Run test to verify it passes**

Run: `python3 -m pytest infrastructure/base/catalyst-onion-app/tests/test_onion_xrd_contract.py -v`
Expected: PASS — 14 passed (3 plain tests plus 11 parametrized absence cases).

- [ ] **Step 5: Commit**

```bash
git add infrastructure/base/catalyst-onion-app/xrd.yaml \
        infrastructure/base/catalyst-onion-app/tests/test_onion_xrd_contract.py
git commit -m "feat(onion-app): XRD contract, and the fields that must not exist

The spec's hardest decisions are refusals -- no onionAddress, no regenerate, no
vpn:false, no storageClassName -- and a refusal has no runtime symptom when it
quietly stops being true. The test asserts ABSENCE for each, because a field added
later with good intentions is exactly how an abstraction grows a way to
irreversibly destroy an identity.

identity.claimName is required with no default: the PVC holds the only
unrecoverable object in the graph, and adoption by provider-kubernetes is unproven
anywhere in this repo."
```

---

### Task 2: CEL rules that make a silently-public service unadmissible

**Files:**
- Modify: `infrastructure/base/catalyst-onion-app/xrd.yaml` (add `x-kubernetes-validations` under `spec`)
- Modify: `infrastructure/base/catalyst-onion-app/tests/test_onion_xrd_contract.py`

**Interfaces:**
- Consumes: the XRD from Task 1.
- Produces: two CEL rules on `spec`, each with a `message`.

- [ ] **Step 1: Write the failing test** — append to the test file

```python
def test_cel_rules_close_the_silent_public_hole(spec_schema):
    """Authorized-with-no-clients and Public-with-clients are both LIES about the gate.
    The first publishes a descriptor anyone can decrypt while the manifest says
    otherwise; the second commits a key list that gates nothing. Both must be rejected
    at admission, because neither has a runtime symptom."""
    rules = spec_schema.get("x-kubernetes-validations", [])
    exprs = " ".join(r["rule"] for r in rules)
    assert "Authorized" in exprs and "size(self.clientAuth.clients)" in exprs
    assert "Public" in exprs
    assert all(r.get("message") for r in rules), "every rule needs an operator-facing message"


@pytest.fixture(scope="module")
def spec_schema(xrd):
    return xrd["spec"]["versions"][0]["schema"]["openAPIV3Schema"]["properties"]["spec"]
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python3 -m pytest infrastructure/base/catalyst-onion-app/tests/test_onion_xrd_contract.py::test_cel_rules_close_the_silent_public_hole -v`
Expected: FAIL — `assert "Authorized" in ""`, because no rules exist yet.

- [ ] **Step 3: Add the rules** — insert immediately after `required: [backend, identity, vpn, clientAuth]` in `xrd.yaml`

```yaml
              # CEL lives at spec level because `self` is the object the rule attaches to,
              # so cross-field rules cannot sit on a leaf. Same placement as the sibling XRD.
              x-kubernetes-validations:
                - rule: "self.clientAuth.mode != 'Authorized' || (has(self.clientAuth.clients) && size(self.clientAuth.clients) > 0)"
                  message: "clientAuth.mode=Authorized requires at least one entry in clientAuth.clients; an empty authorized_clients/ makes tor publish a descriptor any client can decrypt, so the service would be PUBLIC while this manifest claims otherwise"
                - rule: "self.clientAuth.mode != 'Public' || !has(self.clientAuth.clients)"
                  message: "clientAuth.mode=Public must not list clients; a committed key list that gates nothing reads as a control and is not one"
```

- [ ] **Step 4: Run test to verify it passes**

Run: `python3 -m pytest infrastructure/base/catalyst-onion-app/tests/test_onion_xrd_contract.py -v`
Expected: PASS — all tests, including the new one.

- [ ] **Step 5: Commit**

```bash
git add infrastructure/base/catalyst-onion-app/xrd.yaml \
        infrastructure/base/catalyst-onion-app/tests/test_onion_xrd_contract.py
git commit -m "feat(onion-app): reject a silently-public onion at admission

Two shapes are lies about the gate. Authorized-with-no-clients publishes a
descriptor anyone can decrypt while the manifest says otherwise; Public-with-clients
commits a key list that gates nothing. Neither has a runtime symptom, so both are
rejected at admission rather than discouraged in a comment.

CEL sits at spec level because `self` is the object the rule attaches to, so a
cross-field rule cannot live on a leaf -- same placement as the sibling XRD."
```

---

### Task 3: Composition — torrc and authorized-clients ConfigMaps

**Files:**
- Create: `infrastructure/base/catalyst-onion-app/composition.yaml`
- Create: `infrastructure/base/catalyst-onion-app/tests/test_onion_composition.py`

**Interfaces:**
- Consumes: XRD `catalystonionapps.net.catalyst.io` from Tasks 1–2.
- Produces: Composition `catalyst-onion-app` with pipeline step `patch-and-transform` containing composed resources named `torrc` and `onion-clients`.

- [ ] **Step 1: Write the failing test**

```python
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
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python3 -m pytest infrastructure/base/catalyst-onion-app/tests/test_onion_composition.py -v`
Expected: FAIL — collection error, `FileNotFoundError` on `composition.yaml`.

- [ ] **Step 3: Write the composition with its two ConfigMaps**

```yaml
---
apiVersion: apiextensions.crossplane.io/v1
kind: Composition
metadata:
  name: catalyst-onion-app
  labels:
    catalyst.io/composition: catalyst-onion-app
spec:
  compositeTypeRef:
    apiVersion: net.catalyst.io/v1alpha1
    kind: CatalystOnionApp
  mode: Pipeline
  pipeline:
    - step: patch-and-transform
      functionRef:
        name: function-patch-and-transform
      input:
        apiVersion: pt.fn.crossplane.io/v1beta1
        kind: Resources
        resources:
          - name: torrc
            base:
              apiVersion: kubernetes.m.crossplane.io/v1alpha1
              kind: Object
              spec:
                managementPolicies: ['*']
                readiness: {policy: SuccessfulCreate}
                forProvider:
                  manifest:
                    apiVersion: v1
                    kind: ConfigMap
                    metadata:
                      labels:
                        catalyst.io/composition: catalyst-onion-app
                        catalyst.io/managed-by: crossplane
                    data:
                      torrc: |
                        # No SOCKS port. This daemon serves one hidden service; leaving SOCKS
                        # open would make it a proxy for anything that reaches the pod.
                        SocksPort 0
                        Log notice stdout
                        # A SUBDIRECTORY, never the mount root. The NFS provisioner creates the
                        # root owned by ROOT and fsGroup grants group access WITHOUT
                        # transferring ownership, so tor refuses: "not owned by this user
                        # (tor, 100) but by root (0)". What the init container creates, it owns.
                        DataDirectory /var/lib/tor/data
                        HiddenServiceDir /var/lib/tor/data/onion
                        HiddenServicePort 80 BACKEND_SERVICE:BACKEND_PORT
                        HiddenServiceVersion 3
                        HiddenServiceEnableIntroDoSDefense 1
            patches:
              - type: FromCompositeFieldPath
                fromFieldPath: metadata.name
                toFieldPath: metadata.name
                transforms:
                  - type: string
                    string: {type: Format, fmt: "%s-torrc"}
              - type: FromCompositeFieldPath
                fromFieldPath: metadata.namespace
                toFieldPath: spec.forProvider.manifest.metadata.namespace
              - type: CombineFromComposite
                combine:
                  variables:
                    - fromFieldPath: spec.backend.service
                    - fromFieldPath: spec.backend.port
                    - fromFieldPath: spec.identity.subPath
                  strategy: string
                  string:
                    fmt: |
                      SocksPort 0
                      Log notice stdout
                      DataDirectory /var/lib/tor/data
                      HiddenServiceDir /var/lib/tor/data/%[3]s
                      HiddenServicePort 80 %[1]s:%[2]d
                      HiddenServiceVersion 3
                      HiddenServiceEnableIntroDoSDefense 1
                toFieldPath: spec.forProvider.manifest.data.torrc

          - name: onion-clients
            base:
              apiVersion: kubernetes.m.crossplane.io/v1alpha1
              kind: Object
              spec:
                managementPolicies: ['*']
                readiness: {policy: SuccessfulCreate}
                forProvider:
                  manifest:
                    apiVersion: v1
                    kind: ConfigMap
                    metadata:
                      labels:
                        catalyst.io/composition: catalyst-onion-app
                        catalyst.io/managed-by: crossplane
                    # EMITTED IN BOTH MODES, empty under Public. The state of
                    # authorized_clients/ is then explicit in git rather than being the
                    # absence of a file -- the difference between a deliberately public
                    # service and one that went public because something was missed.
                    data: {}
            patches:
              - type: FromCompositeFieldPath
                fromFieldPath: metadata.name
                toFieldPath: metadata.name
                transforms:
                  - type: string
                    string: {type: Format, fmt: "%s-onion-clients"}
              - type: FromCompositeFieldPath
                fromFieldPath: metadata.namespace
                toFieldPath: spec.forProvider.manifest.metadata.namespace
```

- [ ] **Step 4: Run test to verify it passes**

Run: `python3 -m pytest infrastructure/base/catalyst-onion-app/tests/test_onion_composition.py -v`
Expected: PASS — 5 tests plus 5 parametrized absence cases.

- [ ] **Step 5: Commit**

```bash
git add infrastructure/base/catalyst-onion-app/composition.yaml \
        infrastructure/base/catalyst-onion-app/tests/test_onion_composition.py
git commit -m "feat(onion-app): composition skeleton with the two ConfigMaps

torrc keeps SocksPort 0 so the daemon can never become a proxy for whatever else
reaches the pod, and DataDirectory is a CHILD of the mount -- the NFS root is
root-owned and fsGroup grants access without ownership, so tor refuses to start on
the root itself.

The authorized-clients ConfigMap is emitted in BOTH modes, empty under Public. The
state of that directory is then explicit in git rather than being the absence of a
file, which is the difference between a deliberately public service and one that
went public because something was missed.

Tests assert what the composition must NEVER emit: Namespace (an ArgoCD prune
cascades), the identity PVC, VPNConsumer, Secret, and Job (immutable spec, so a
composed Job wedges permanently -- Crossplane has no BeforeHookCreation)."
```

---

### Task 4: Composition — the Deployment

**Files:**
- Modify: `infrastructure/base/catalyst-onion-app/composition.yaml`
- Modify: `infrastructure/base/catalyst-onion-app/tests/test_onion_composition.py`

**Interfaces:**
- Consumes: `resources` fixture from Task 3.
- Produces: composed resource named `deployment`, containers `gluetun` and `tor`, init containers `gluetun-catalog` and `prepare-onion-dir`.

- [ ] **Step 1: Write the failing test** — append

```python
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
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python3 -m pytest infrastructure/base/catalyst-onion-app/tests/test_onion_composition.py -k deployment -v`
Expected: FAIL — `KeyError: 'deployment'` in the `pod_spec` fixture.

- [ ] **Step 3: Add the Deployment resource** — append to the `resources:` list in `composition.yaml`

```yaml
          - name: deployment
            base:
              apiVersion: kubernetes.m.crossplane.io/v1alpha1
              kind: Object
              spec:
                managementPolicies: ['*']
                readiness: {policy: SuccessfulCreate}
                forProvider:
                  manifest:
                    apiVersion: apps/v1
                    kind: Deployment
                    metadata:
                      labels:
                        catalyst.io/composition: catalyst-onion-app
                        catalyst.io/managed-by: crossplane
                    spec:
                      replicas: 1
                      # RECREATE, never RollingUpdate. Two tor daemons publishing one
                      # identity key is the single thing that must never happen, and a
                      # rolling update would briefly do exactly that.
                      strategy: {type: Recreate}
                      template:
                        metadata:
                          annotations:
                            # NOT OPTIONAL. velero-weekly-full runs includedNamespaces ['*']
                            # with defaultVolumesToFsBackup false -- which IS the
                            # annotation-opt-in path -- and node-agent runs on all five
                            # nodes. This one line buys weekly backup of the only
                            # unrecoverable object in the stack, with no schedule edit.
                            backup.velero.io/backup-volumes: tor-data
                        spec:
                          automountServiceAccountToken: false
                          securityContext:
                            fsGroup: 101
                            seccompProfile: {type: RuntimeDefault}
                          initContainers:
                            # NAME IS LOAD-BEARING. The ProtonVPN operator finds this
                            # receipt by this exact name and reads its termination message
                            # as the catalog digest. Rename it and the coverage card reads
                            # "Unknown startup file" with no eligible-exit count.
                            - name: gluetun-catalog
                              image: busybox:1.38.0@sha256:a46257e06c82ad85242d0d38077d0a52d9896389ca60a1a59d3463db586e5fa4
                              command: [sh, -ec]
                              args:
                                - |
                                  gzip -dc /catalog/servers.json.gz > /gluetun/servers.json
                                  echo "catalog staged" > /dev/termination-log
                              securityContext:
                                runAsUser: 100
                                runAsGroup: 101
                                runAsNonRoot: true
                                allowPrivilegeEscalation: false
                                capabilities: {drop: [ALL]}
                              volumeMounts:
                                - {name: catalog-input, mountPath: /catalog, readOnly: true}
                                - {name: gluetun-servers, mountPath: /gluetun}
                            - name: prepare-onion-dir
                              image: busybox:1.38.0@sha256:a46257e06c82ad85242d0d38077d0a52d9896389ca60a1a59d3463db586e5fa4
                              command: [sh, -ec]
                              args:
                                - |
                                  D=/var/lib/tor/data
                                  mkdir -p "$D/onion/authorized_clients"
                                  chmod 0700 "$D" "$D/onion"
                                  cp /clients/*.auth "$D/onion/authorized_clients/" 2>/dev/null || true
                                  echo "onion dir staged 0700"
                              securityContext:
                                runAsUser: 100
                                runAsGroup: 101
                                runAsNonRoot: true
                                allowPrivilegeEscalation: false
                                capabilities: {drop: [ALL]}
                              volumeMounts:
                                - {name: tor-data, mountPath: /var/lib/tor}
                                - {name: onion-clients, mountPath: /clients, readOnly: true}
                          containers:
                            - name: gluetun
                              image: qmcgaw/gluetun:v3.41.3@sha256:fa19cc76b2af13d57a8d3dc3066f2ada061b1c761b8aecf989b3877c0486e027
                              securityContext:
                                capabilities: {add: [NET_ADMIN]}
                              env:
                                - {name: VPN_SERVICE_PROVIDER, value: custom}
                                - {name: VPN_TYPE, value: wireguard}
                                - {name: HTTPPROXY, value: "on"}
                                - {name: FIREWALL_INPUT_PORTS, value: "8000,8888"}
                                - {name: FIREWALL_OUTBOUND_SUBNETS, value: "10.244.0.0/16,10.96.0.0/12"}
                                # MANDATORY the moment HiddenServicePort names a Service.
                                # gluetun rewrites resolv.conf to 1.1.1.1 otherwise and no
                                # *.svc name resolves at all.
                                - {name: DNS_KEEP_NAMESERVER, value: "on"}
                              volumeMounts:
                                - {name: gluetun-servers, mountPath: /gluetun}
                            - name: tor
                              image: docker.io/osminogin/tor-simple:0.4.9.18@sha256:66ef601cad46f8058aaf5f5ce99844bf3ac02754696d283a71cb3e3b7caaad3d
                              # BOTH command and args. The image declares only Cmd, so args
                              # alone make the kubelet exec "-f /etc/tor/torrc" as the
                              # entrypoint and the container dies immediately.
                              command: ["tor"]
                              args: ["-f", "/etc/tor/torrc"]
                              securityContext:
                                runAsUser: 100
                                runAsGroup: 101
                                runAsNonRoot: true
                                allowPrivilegeEscalation: false
                                readOnlyRootFilesystem: true
                                capabilities: {drop: [ALL]}
                              volumeMounts:
                                - {name: tor-data, mountPath: /var/lib/tor}
                                - {name: torrc, mountPath: /etc/tor/torrc, subPath: torrc, readOnly: true}
                              resources:
                                requests: {cpu: 20m, memory: 64Mi}
                                limits: {memory: 256Mi}
                          volumes:
                            - {name: gluetun-servers, emptyDir: {}}
                            - {name: catalog-input, configMap: {name: protonvpn-gluetun}}
            patches:
              - type: FromCompositeFieldPath
                fromFieldPath: metadata.name
                toFieldPath: metadata.name
              - type: FromCompositeFieldPath
                fromFieldPath: metadata.namespace
                toFieldPath: spec.forProvider.manifest.metadata.namespace
              - type: FromCompositeFieldPath
                fromFieldPath: spec.identity.claimName
                toFieldPath: spec.forProvider.manifest.spec.template.spec.volumes[2].persistentVolumeClaim.claimName
```

- [ ] **Step 4: Run test to verify it passes**

Run: `python3 -m pytest infrastructure/base/catalyst-onion-app/tests/test_onion_composition.py -v`
Expected: PASS — all tests.

- [ ] **Step 5: Commit**

```bash
git add infrastructure/base/catalyst-onion-app/composition.yaml \
        infrastructure/base/catalyst-onion-app/tests/test_onion_composition.py
git commit -m "feat(onion-app): the tor + gluetun Deployment

Four things here are load-bearing and each has cost someone an outage:

  * gluetun-catalog is not a description -- the operator finds the receipt by that
    exact name and reads its termination message as the catalog digest.
  * tor gets a NUMERIC runAsUser. runAsNonRoot alone is refused for an image that
    names its user, surfacing as CreateContainerConfigError, the same symptom a
    missing secret key gives.
  * DNS_KEEP_NAMESERVER=on is mandatory once HiddenServicePort names a Service;
    gluetun rewrites resolv.conf to 1.1.1.1 otherwise and no *.svc name resolves.
  * command AND args, because the image declares only Cmd.

Recreate, never RollingUpdate: two tor daemons publishing one identity key is the
single thing that must never happen.

The Velero annotation is stamped unconditionally -- an onion app the platform
creates is one the platform backs up."
```

---

### Task 5: Composition — the NetworkPolicy that closes the key disclosure

**Files:**
- Modify: `infrastructure/base/catalyst-onion-app/composition.yaml`
- Modify: `infrastructure/base/catalyst-onion-app/tests/test_onion_composition.py`

**Interfaces:**
- Consumes: `resources` fixture.
- Produces: composed resource named `control-policy`.

- [ ] **Step 1: Write the failing test** — append

```python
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
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python3 -m pytest infrastructure/base/catalyst-onion-app/tests/test_onion_composition.py -k control_policy -v`
Expected: FAIL — `KeyError: 'control-policy'`.

- [ ] **Step 3: Add the NetworkPolicy resource** — append to `resources:`

```yaml
          - name: control-policy
            base:
              apiVersion: kubernetes.m.crossplane.io/v1alpha1
              kind: Object
              spec:
                managementPolicies: ['*']
                readiness: {policy: SuccessfulCreate}
                forProvider:
                  manifest:
                    # PLAIN NetworkPolicy, never CiliumNetworkPolicy. Cilium
                    # endpointSelectors have matched NOTHING against the dotted
                    # app.kubernetes.io/name label in this cluster, and a policy that
                    # selects nothing is indistinguishable from one that works.
                    apiVersion: networking.k8s.io/v1
                    kind: NetworkPolicy
                    metadata:
                      labels:
                        catalyst.io/composition: catalyst-onion-app
                        catalyst.io/managed-by: crossplane
                    spec:
                      policyTypes: [Ingress]
                      ingress:
                        # Closes a real disclosure: with HTTP_CONTROL_SERVER_AUTH=false an
                        # unauthenticated GET /v1/vpn/settings returns the WireGuard PRIVATE
                        # KEY in cleartext to any pod in the cluster, and :8888 is an open
                        # anonymising proxy. RBAC cannot protect a value a process hands out
                        # over HTTP. Only the operator may reach these.
                        - from:
                            - namespaceSelector:
                                matchLabels: {kubernetes.io/metadata.name: vpn-gateway}
                              podSelector:
                                matchLabels: {app.kubernetes.io/name: protonvpn-cert-manager}
                          ports:
                            - {protocol: TCP, port: 8000}
                            - {protocol: TCP, port: 8888}
            patches:
              - type: FromCompositeFieldPath
                fromFieldPath: metadata.name
                toFieldPath: metadata.name
                transforms:
                  - type: string
                    string: {type: Format, fmt: "%s-control"}
              - type: FromCompositeFieldPath
                fromFieldPath: metadata.namespace
                toFieldPath: spec.forProvider.manifest.metadata.namespace
```

- [ ] **Step 4: Run test to verify it passes**

Run: `python3 -m pytest infrastructure/base/catalyst-onion-app/tests/test_onion_composition.py -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add infrastructure/base/catalyst-onion-app/composition.yaml \
        infrastructure/base/catalyst-onion-app/tests/test_onion_composition.py
git commit -m "feat(onion-app): NetworkPolicy closing the gluetun control API

With HTTP_CONTROL_SERVER_AUTH=false an unauthenticated GET /v1/vpn/settings returns
the WireGuard private key in cleartext to any pod in the cluster, and :8888 is an
open anonymising proxy. RBAC cannot protect a value a process hands out over HTTP,
so the only control is the network.

Plain networking.k8s.io/v1, never Cilium: endpointSelectors have matched NOTHING
against the dotted app.kubernetes.io/name label here, and a policy that selects
nothing is indistinguishable from one that works."
```

---

### Task 6: Provider wiring, kustomization, and Flux registration

**Files:**
- Create: `infrastructure/base/catalyst-onion-app/provider-wiring.yaml`
- Create: `infrastructure/base/catalyst-onion-app/kustomization.yaml`
- Create: `clusters/catalyst-cluster/catalyst-onion-app.yaml`
- Modify: `clusters/catalyst-cluster/flux-system/kustomization.yaml`
- Create: `infrastructure/base/catalyst-onion-app/tests/test_onion_wiring.py`

**Interfaces:**
- Consumes: all files from Tasks 1–5.
- Produces: a Flux Kustomization named `catalyst-onion-app`, registered.

- [ ] **Step 1: Write the failing test**

```python
"""Registration, which is the gate that fails SILENTLY.

Every resources: list in this repo is hand-maintained and NOT globbed. A file without a
line in one is inert: nothing errors, nothing warns, and the object simply never exists.
"""
from pathlib import Path

import pytest
import yaml

_ROOT = next(p for p in Path(__file__).resolve().parents if (p / "pytest.ini").exists())
BASE = _ROOT / "infrastructure/base/catalyst-onion-app"
FLUX_LIST = _ROOT / "clusters/catalyst-cluster/flux-system/kustomization.yaml"

pytestmark = pytest.mark.security_posture


def test_component_kustomization_lists_every_yaml():
    k = yaml.safe_load((BASE / "kustomization.yaml").read_text())
    on_disk = {p.name for p in BASE.glob("*.yaml")} - {"kustomization.yaml"}
    assert set(k["resources"]) == on_disk, "a file not in resources: is inert and silent"


def test_flux_kustomization_is_registered():
    listed = yaml.safe_load(FLUX_LIST.read_text())["resources"]
    assert "../catalyst-onion-app.yaml" in listed


def test_provider_wiring_grants_no_secrets():
    """The composite emits no Secret and must not be able to. Saying so in RBAC is
    stronger than saying so in a comment."""
    docs = [d for d in yaml.safe_load_all((BASE / "provider-wiring.yaml").read_text()) if d]
    rules = [r for d in docs if d["kind"] == "ClusterRole" for r in d["rules"]]
    granted = {res for r in rules for res in r["resources"]}
    assert "secrets" not in granted
    assert {"deployments", "configmaps", "networkpolicies"} <= granted
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python3 -m pytest infrastructure/base/catalyst-onion-app/tests/test_onion_wiring.py -v`
Expected: FAIL — `FileNotFoundError` on `kustomization.yaml`.

- [ ] **Step 3: Write the three files and the registration line**

`provider-wiring.yaml`:
```yaml
---
# provider-kubernetes is granted nothing over non-core kinds by default, so a composition
# that emits them needs this or every Object reports a permissions error.
#
# NO `secrets`. The composite emits none and must not be able to; RBAC is a stronger
# statement of that than a comment is.
apiVersion: rbac.authorization.k8s.io/v1
kind: ClusterRole
metadata:
  name: crossplane-provider-kubernetes-onion-app
rules:
  - apiGroups: [apps]
    resources: [deployments]
    verbs: [get, list, watch, create, update, patch, delete]
  - apiGroups: [""]
    resources: [configmaps]
    verbs: [get, list, watch, create, update, patch, delete]
  - apiGroups: [networking.k8s.io]
    resources: [networkpolicies]
    verbs: [get, list, watch, create, update, patch, delete]
---
apiVersion: rbac.authorization.k8s.io/v1
kind: ClusterRoleBinding
metadata:
  name: crossplane-provider-kubernetes-onion-app
roleRef:
  apiGroup: rbac.authorization.k8s.io
  kind: ClusterRole
  name: crossplane-provider-kubernetes-onion-app
subjects:
  - kind: ServiceAccount
    name: provider-kubernetes
    namespace: crossplane-system
```

`kustomization.yaml`:
```yaml
---
apiVersion: kustomize.config.k8s.io/v1beta1
kind: Kustomization
resources:
  - xrd.yaml
  - composition.yaml
  - provider-wiring.yaml
```

`clusters/catalyst-cluster/catalyst-onion-app.yaml`:
```yaml
---
apiVersion: kustomize.toolkit.fluxcd.io/v1
kind: Kustomization
metadata:
  name: catalyst-onion-app
  namespace: flux-system
spec:
  interval: 30m
  path: ./infrastructure/base/catalyst-onion-app
  prune: true
  sourceRef:
    kind: GitRepository
    name: flux-system
  dependsOn:
    - name: crossplane
```

Then add `- ../catalyst-onion-app.yaml` (indented two spaces) to the `resources:` list in `clusters/catalyst-cluster/flux-system/kustomization.yaml`.

- [ ] **Step 4: Run tests and validate the build**

Run: `python3 -m pytest infrastructure/base/catalyst-onion-app/tests/ -v`
Expected: PASS — all three test files.

Run: `kubectl kustomize --load-restrictor LoadRestrictionsNone infrastructure/base/catalyst-onion-app | grep -c '^kind:'`
Expected: `4` (XRD, Composition, ClusterRole, ClusterRoleBinding).

- [ ] **Step 5: Commit**

```bash
git add infrastructure/base/catalyst-onion-app/ clusters/catalyst-cluster/catalyst-onion-app.yaml \
        clusters/catalyst-cluster/flux-system/kustomization.yaml
git commit -m "feat(onion-app): provider wiring and Flux registration

provider-kubernetes is granted nothing over non-core kinds by default, so the
composition needs an explicit ClusterRole or every Object reports a permissions
error. It grants deployments, configmaps and networkpolicies -- and deliberately
NOT secrets, because the composite emits none and RBAC is a stronger statement of
that than a comment.

A test asserts the component kustomization lists every yaml beside it and that the
Flux Kustomization is registered. Both lists are hand-maintained and not globbed,
so an unregistered file is inert AND silent -- nothing errors and the object simply
never exists."
```

---

### Task 7: Prove it against a real claim

**Files:**
- Create: `infrastructure/base/catalyst-onion-app/tests/test_onion_live.py`

**Interfaces:**
- Consumes: the deployed XRD and Composition.
- Produces: nothing; this is the acceptance gate.

- [ ] **Step 1: Write the live test**

```python
"""Live acceptance. Requires --live and a reconciled cluster.

Asserts the ABSENCES that matter, against the running API rather than the YAML -- the
repo's dominant defect class is a change that is real in a manifest and absent from the
thing that runs.
"""
import json
import subprocess

import pytest

pytestmark = [pytest.mark.integration, pytest.mark.live]

NS = "tor-onion"
CLAIM = "onion-smoke"


def _kubectl(*args):
    return subprocess.run(["kubectl", *args], capture_output=True, text=True, timeout=60).stdout


def test_xrd_is_established():
    out = _kubectl("get", "xrd", "catalystonionapps.net.catalyst.io", "-o", "json")
    conds = {c["type"]: c["status"] for c in json.loads(out)["status"]["conditions"]}
    assert conds.get("Established") == "True"


def test_claim_emits_exactly_four_objects():
    out = _kubectl("get", "objects.kubernetes.m.crossplane.io", "-A", "-o", "json")
    mine = [o for o in json.loads(out)["items"]
            if o["metadata"].get("labels", {}).get("catalyst.io/composition") == "catalyst-onion-app"]
    kinds = sorted(o["spec"]["forProvider"]["manifest"]["kind"] for o in mine)
    assert kinds == ["ConfigMap", "ConfigMap", "Deployment", "NetworkPolicy"]


def test_composite_owns_no_pvc_and_no_namespace():
    """The decision the whole design rests on, checked against the live API."""
    out = _kubectl("get", "objects.kubernetes.m.crossplane.io", "-A", "-o", "json")
    kinds = {o["spec"]["forProvider"]["manifest"]["kind"] for o in json.loads(out)["items"]
             if o["metadata"].get("labels", {}).get("catalyst.io/composition") == "catalyst-onion-app"}
    assert "PersistentVolumeClaim" not in kinds
    assert "Namespace" not in kinds
```

- [ ] **Step 2: Apply a smoke claim and reconcile**

```bash
kubectl apply -f - <<'EOF'
apiVersion: net.catalyst.io/v1alpha1
kind: CatalystOnionApp
metadata: {name: onion-smoke, namespace: tor-onion}
spec:
  backend: {service: tor-onion-site, port: 80, selector: {app.kubernetes.io/name: tor-onion-site}}
  identity: {claimName: onion-smoke-data}
  vpn: {secretRef: {name: protonvpn-v3, key: tor-onion}}
  clientAuth: {mode: Public}
EOF
```

Expected: accepted. Then verify the CEL rules actually reject bad input — a guard never seen to fail has not been tested:

```bash
kubectl apply --dry-run=server -f - <<'EOF'
apiVersion: net.catalyst.io/v1alpha1
kind: CatalystOnionApp
metadata: {name: onion-bad, namespace: tor-onion}
spec:
  backend: {service: x, port: 80, selector: {a: b}}
  identity: {claimName: y}
  vpn: {secretRef: {name: protonvpn-v3, key: tor-onion}}
  clientAuth: {mode: Authorized}
EOF
```

Expected: REJECTED with the "requires at least one entry in clientAuth.clients" message.

- [ ] **Step 3: Run the live suite**

Run: `python3 -m pytest infrastructure/base/catalyst-onion-app/tests/test_onion_live.py --live -v`
Expected: PASS — 3 tests.

- [ ] **Step 4: Delete the smoke claim and confirm the PVC survives**

```bash
kubectl delete catalystonionapp -n tor-onion onion-smoke
kubectl get pvc -n tor-onion onion-smoke-data
```

Expected: the PVC still exists. This is the proof of the central decision — deleting the claim must never be able to destroy an identity.

- [ ] **Step 5: Commit**

```bash
git add infrastructure/base/catalyst-onion-app/tests/test_onion_live.py
git commit -m "test(onion-app): live acceptance, including the absences

Checks against the running API rather than the YAML, because this repo's dominant
defect class is a change that is real in a manifest and absent from the thing that
runs.

The load-bearing assertion is that the composite owns no PVC and no Namespace, and
the load-bearing manual step is deleting the claim and watching the PVC survive --
deleting a claim must never be able to destroy an identity that cannot be reissued.

Also exercises the CEL rules with input they must reject. A guard that has never
been seen to fail has not been tested."
```

---

## Follow-up work, deliberately out of scope

- **Migrating `tor-onion-site` to a repo-backed ArgoCD deployment** — its own plan. It consumes this abstraction; it does not belong inside it.
- **`status.onionAddress`** — needs an Observe-only Object plus `toCompositeFieldPath`, neither of which has precedent here. `status.url` on the sibling XRD is the cautionary case: declared, never populated.
- **Declarative 1Password mirroring** — the Connect token is read-only today (MEASURED: ESO logs `403: token does not have permission to perform create`), so every `PushSecret` to that vault fails. Identity backup is a deliberate `op` CLI step until that is granted.

---

## Outcome — 2026-12-17

**Still live, still inert.** The `CatalystOnionApp` XRD and composition remain established
with no claims against them. The Ahmia/ONION GOBLIN stack continues to declare its onion
directly rather than through the composite.

**One finding from this session is load-bearing for anyone who adopts it.** The composite
deliberately never owns the identity PVC (`spec.identity.claimName` is required with no
default). This session proved why that matters from the opposite direction: the ahmia onion
key's `PushSecret` backup had **never once succeeded**, so had the composite been allowed to
recreate that volume, the address would have been unrecoverable. Any composite that provisions
an onion must also verify its backup by **restoring** it — comparing a truncated sha256 and
the byte length — because both backup paths tried here reported success while holding either
nothing or a corrupted key.
