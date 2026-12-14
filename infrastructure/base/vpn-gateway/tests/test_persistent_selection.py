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
        ("infrastructure/base/vpn-gateway", "gluetun", "gateway"),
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


def test_gateway_restores_cluster_dns_on_gluetun_restart(tmp_path):
    pod = resource("infrastructure/base/vpn-gateway", "Deployment", "gluetun")["spec"][
        "template"
    ]["spec"]
    init = next(c for c in pod["initContainers"] if c["name"] == "gluetun-catalog")
    vpn = next(c for c in pod["containers"] if c["name"] == "gluetun")
    assert {"name": "ndots", "value": "1"} in pod["dnsConfig"]["options"]
    for c in (init, vpn):
        assert c["command"] == ["/bin/sh", "-ec"]
        assert any(
            m["mountPath"] == "/gluetun" and m["name"] == "gluetun-servers"
            for m in c["volumeMounts"]
        )
    # Exercise the rendered shell against a fake pod filesystem. Kubernetes
    # reuses resolv.conf and emptyDir on a container-only restart.
    assert vpn["args"][0].strip().endswith("exec /gluetun-entrypoint")
    snapshot = init["args"][0].split("cp -f /catalog/")[0]
    start = vpn["args"][0].replace("exec /gluetun-entrypoint", "cat /etc/resolv.conf")
    resolv = tmp_path / "resolv.conf"
    cluster = "nameserver 10.0.0.10\nsearch svc.cluster.local\noptions ndots:1\n"

    def run(script):
        script = script.replace("/etc/resolv.conf", "./resolv.conf").replace(
            "/gluetun/pod-resolv.conf", "./pod-resolv.conf"
        )
        assert "/etc/" not in script and "/gluetun/" not in script
        return subprocess.run(
            ["sh", "-ec", script], cwd=tmp_path, capture_output=True, text=True
        )

    resolv.write_text(cluster)
    assert run(start).returncode != 0
    assert run(snapshot).returncode == 0
    for _ in range(2):
        result = run(start)
        assert result.returncode == 0 and result.stdout == cluster
        resolv.write_text("nameserver 127.0.0.1\n")
