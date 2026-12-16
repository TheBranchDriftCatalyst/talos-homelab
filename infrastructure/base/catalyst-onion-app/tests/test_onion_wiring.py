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
