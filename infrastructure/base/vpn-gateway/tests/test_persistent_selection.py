"""Verify the rendered contract between Gluetun, the catalog and the VPN operator."""

import os
import subprocess
from pathlib import Path

import pytest
import yaml

ROOT = next(p for p in Path(__file__).resolve().parents if (p / "pytest.ini").exists())
pytestmark = pytest.mark.security_posture


def resource(folder, kind, name):
    rendered = subprocess.check_output(["kubectl", "kustomize", str(ROOT / folder)])
    return next(
        r
        for r in yaml.safe_load_all(rendered)
        if r and r["kind"] == kind and r["metadata"]["name"] == name
    )


@pytest.mark.parametrize(
    ("folder", "deployment", "consumer"),
    [
        ("applications/arr-stack/overlays/themepark", "qbittorrent", "qbittorrent"),
    ],
)
def test_startup_requires_current_pod_and_exact_server(
    folder, deployment, consumer, tmp_path
):
    spec = resource(
        "infrastructure/base/protonvpn-cert-manager", "VPNConsumer", consumer
    )["spec"]
    assert spec["tunnel"]["persistSelection"] and spec["rotation"]["mode"] == "Server"
    work = resource(folder, "Deployment", deployment)["spec"]
    assert work["strategy"]["type"] == "Recreate" and work["replicas"] == 1
    pod = work["template"]["spec"]
    gluetun = next(c for c in pod["containers"] if c["name"] == "gluetun")
    env = {e["name"]: e for e in gluetun["env"]}
    assert not {"SERVER_COUNTRIES", "SERVER_COUNTRY", "SERVER_NAME"} & env.keys()
    assert env["SERVER_NAMES"]["valueFrom"]["configMapKeyRef"] == {
        "name": "protonvpn-gluetun",
        "key": f"pin.{consumer}",
        "optional": False,
    }
    init = pod["initContainers"]
    gate = next(c for c in init if c["name"] == "cleanup-routes")
    assert next(
        i for i, c in enumerate(init) if c["name"] == "gluetun-catalog"
    ) < init.index(gate)
    uid = next(e for e in gate["env"] if e["name"] == "POD_UID")
    assert uid["valueFrom"]["fieldRef"]["fieldPath"] == "metadata.uid"
    mount = next(v for v in gate["volumeMounts"] if v["mountPath"] == "/selection")
    assert mount["readOnly"]
    volume = next(v for v in pod["volumes"] if v["name"] == mount["name"])["configMap"]
    assert volume["name"] == "protonvpn-gluetun"
    assert volume["items"] == [{"key": f"pod.{consumer}", "path": "pod"}]
    # Run just the approval check, never the actual network initialization.
    script = gate["command"][-1].split('echo "', 1)[0]
    assert "until" in script and "/selection/pod" in script
    check = script.replace("/selection/pod", "./pod").replace("sleep 2", "exit 42")

    def result(uid):
        return subprocess.run(
            ["sh", "-c", check],
            cwd=tmp_path,
            env={**os.environ, "POD_UID": uid},
            timeout=2,
        ).returncode

    assert result("new") == 42
    (tmp_path / "pod").write_text("old")
    assert result("new") == 42
    assert result("") != 0
    (tmp_path / "pod").write_text("new")
    assert result("new") == 0


def test_shared_chain_exit_pool_and_entry_policy():
    folder = "infrastructure/base/protonvpn-cert-manager"
    chain = resource(folder, "VPNChain", "shared-chain")["spec"]
    assert chain["enabled"] and chain["requireDistinctCountries"]
    assert chain["allowedCountries"] == ["CH", "RO"]
    assert len(chain["hops"]) == 2
    rotation = chain["exitRotation"]
    assert rotation["interval"] == "24h"
    assert len(rotation["alternates"]) == 2
    checks = chain["verification"]
    assert (checks["mode"], checks["host"], checks["port"]) == ("CloudflareTrace", "www.cloudflare.com", 443)
    assert checks["dns"] == "10.2.0.1"
    assert [c["expectedExit"] for c in [checks, *rotation["alternates"]]] == [
        "159.26.117.0/24", "185.181.100.0/24", "159.26.117.0/24"
    ]
    sts = resource(folder, "StatefulSet", "shared-chain")["spec"]
    assert sts["replicas"] == 1
    pod = sts["template"]["spec"]
    assert not pod["automountServiceAccountToken"]
    assert len(pod["containers"]) == 1 and not pod.get("hostNetwork")
    agent = pod["containers"][0]
    assert agent["command"] == ["/chain-agent"] and agent["args"] == ["gateway"]
    assert agent["securityContext"]["capabilities"] == {"drop": ["ALL"]}
    mounts = {m["mountPath"]: m["name"] for m in agent["volumeMounts"] if m["readOnly"]}
    files = {v["name"]: v["secret"] for v in pod["volumes"]}
    secrets = set()
    for i, hop in enumerate(chain["hops"], 1):
        provider = resource(folder, "VPNProvider", hop["providerRef"])
        assert provider["metadata"]["annotations"]["vpn.catalyst.io/chain"] == "vpn-gateway/shared-chain"
        ref = provider["spec"]["credentials"]
        assert ref["namespace"] == "vpn-gateway"
        secret = files[mounts[f"/etc/chain/hop-{i}"]]
        assert secret["secretName"] == ref["name"]
        secrets.add(ref["name"])
        assert secret["items"] == [
            {"key": f"wg{n}.conf", "path": f"wg{n}.conf"} for n in range(1 if i == 1 else 3)
        ]
    assert len(secrets) == 2
    policy = resource(folder, "NetworkPolicy", "shared-chain")["spec"]
    assert policy["podSelector"] == sts["selector"]
    assert policy["egress"] == [{
        "to": [{"ipBlock": {"cidr": "89.222.97.1/32"}}],
        "ports": [{"protocol": "UDP", "port": 51820}],
    }]
    assert policy["ingress"][1] == {
        "from": [{"podSelector": {"matchLabels": {"vpn-gateway.io/egress": "proxy"}}}],
        "ports": [{"protocol": "TCP", "port": 8080}],
    }
