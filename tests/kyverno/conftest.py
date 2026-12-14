"""Kyverno policy-enforcement suite — shared fixtures.

Every probe in this suite drives the REAL admission chain with
`kubectl apply --server-side --dry-run=server`, which returns the object Kyverno
actually produced (for mutate) or the policy's own deny message (for validate),
and leaves nothing behind in the cluster.

WHY NOT status.ready: it reports only that Kyverno PARSED the policy. A policy can
be ready=True and firing on nothing. Combined with the fact that Kyverno's injected
fields never show as Flux drift, a policy that has silently stopped working produces
no signal anywhere -- which is the entire reason this suite exists.
"""
import json
import os
import subprocess

import pytest

LIVE = os.environ.get("POSTURE_LIVE") == "1"


def _kubectl(args, stdin=None, timeout=60):
    return subprocess.run(["kubectl", *args], input=stdin, capture_output=True,
                          text=True, timeout=timeout)


@pytest.fixture(scope="session")
def live_policies():
    """Every legacy ClusterPolicy on the cluster, as {name: [effective rule actions]}.

    DERIVED, never a literal list. A hand-written inventory of what to probe is the
    same defect class as a parametrize list nothing checks: delete a row and the
    suite goes green while covering less.
    """
    r = _kubectl(["get", "clusterpolicy", "-o", "json"])
    if r.returncode != 0:
        pytest.skip(f"cannot list clusterpolicies: {r.stderr.strip()[:200]}")
    out = {}
    for p in json.loads(r.stdout).get("items", []):
        spec = p["spec"]
        rules = []
        for rule in spec.get("rules") or []:
            kinds = [k for k in ("mutate", "validate", "generate") if k in rule]
            action = (rule.get("validate") or {}).get("failureAction") or \
                spec.get("validationFailureAction", "-")
            rules.append({"name": rule.get("name"), "kinds": kinds,
                          "action": action if "validate" in kinds else None})
        out[p["metadata"]["name"]] = rules
    return out


@pytest.fixture
def admit():
    """Push a manifest through admission as a server-side dry-run.

    Returns (ok, obj_or_message). ok=True means admitted, and obj is the object AS
    MUTATED -- which is the only trustworthy evidence a mutate rule fired. ok=False
    means a validate rule denied it, and the message is the policy's own text.
    """
    def _admit(manifest: str):
        r = _kubectl(["apply", "--server-side", "--dry-run=server", "-f", "-", "-o", "json"],
                     stdin=manifest)
        if r.returncode != 0:
            return False, (r.stderr or r.stdout)
        try:
            return True, json.loads(r.stdout)
        except json.JSONDecodeError:  # admitted but not JSON -- treat as a probe fault
            pytest.fail(f"admitted but response was not JSON: {r.stdout[:300]}")
    return _admit
