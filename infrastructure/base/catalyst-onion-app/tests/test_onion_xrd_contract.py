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


def test_vpn_cannot_become_a_disableable_flag(spec_props):
    """Measured on this network: a pod with no tunnel leaves tor sitting at
    'Bootstrapped 5% (conn)' with NO error logged. If `vpn` ever became a boolean
    (or gained a default), a consumer could set/default it to false and the composite
    would silently build a hidden service that never publishes -- no crash, no event,
    just a descriptor that never reaches a directory authority."""
    vpn = spec_props["vpn"]
    assert vpn["type"] == "object"
    assert vpn["required"] == ["secretRef"]
    assert "default" not in vpn


def test_client_auth_mode_has_no_default(spec_props):
    """The public-or-private choice has to be written down. A `default: Public` on
    `mode` would satisfy every other assertion in this file -- required-key membership,
    the forbidden-field scan -- while quietly making every under-specified claim public
    by default, with no event or error marking the moment it happened."""
    mode = spec_props["clientAuth"]["properties"]["mode"]
    assert "default" not in mode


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
