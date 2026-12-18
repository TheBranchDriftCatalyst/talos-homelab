"""Offline checks for the exact Python shipped in the qBittorrent port-sync sidecar."""

import hmac
import io
import json
from urllib.parse import parse_qs
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
import yaml


def prefs(port=46156, iface="tun0", address="", random=False):
    return dict(
        listen_port=port,
        current_network_interface=iface,
        current_interface_address=address,
        random_port=random,
    )


@pytest.fixture
def agent(monkeypatch):
    path = Path(__file__).parents[2] / "downloads/qbittorrent/deployment.yaml"
    containers = yaml.safe_load(path.read_text())["spec"]["template"]["spec"][
        "containers"
    ]
    script = next(c for c in containers if c["name"] == "port-sync")["args"][0]
    compile(script, str(path), "exec")
    definitions, marker, _ = script.partition("# Metrics server in a daemon thread")
    assert marker
    monkeypatch.setenv("POD_UID", "test-pod")
    monkeypatch.setenv("FORWARDING_KEY", "test-only")
    ns = {}
    exec(definitions, ns)
    ns["fetch"] = lambda url: {"port": 46156, **prefs()}
    ns["generation"] = MagicMock(return_value=1)
    ns["real_listening"] = ns["listening"]
    ns["listening"] = MagicMock(return_value=True)
    assert "restart_vpn" not in ns and "pf_watchdog" not in ns
    return ns


def read_endpoint(agent):
    handler = MagicMock(path="/v1/forwarded-endpoint", wfile=io.BytesIO())
    challenge = "0123456789abcdef0123456789"
    handler.headers = {"X-Forward-Challenge": challenge}
    agent["MetricsHandler"].do_GET(handler)
    if handler.send_response.call_args.args[0] == 200:
        data = f"test-pod\n{challenge}\n".encode() + handler.wfile.getvalue()
        signature = hmac.digest(b"test-only", data, "sha256").hex()
        handler.send_header.assert_any_call("X-Forward-Signature", signature)
    else:
        assert all(
            c.args[0] != "X-Forward-Signature"
            for c in handler.send_header.call_args_list
        )
    handler.send_header.assert_any_call("Cache-Control", "no-store")
    return handler.send_response.call_args.args[0], json.loads(handler.wfile.getvalue())


# NAT-PMP external IPv4 response, epoch 0.
REPLY = bytes([0, 128, 0, 0, 0, 0, 0, 0, 212, 92, 104, 235])


def test_only_reads_external_address_and_expires_snapshot(agent):
    with (
        patch("socket.socket") as factory,
        patch("time.monotonic", return_value=100) as now,
    ):
        sock = factory.return_value.__enter__.return_value
        sock.recv.return_value = REPLY
        assert read_endpoint(agent) == (503, {})
        for timestamp in (100, 130, 160):
            now.return_value = timestamp
            agent["reconcile"]()
            if timestamp < 160:
                assert read_endpoint(agent) == (503, {})
        status, obs = read_endpoint(agent)
        assert status == 200 and obs["ip"] == "212.92.104.235" and obs["port"] == 46156
        assert len(bytes.fromhex(obs["session"])) == 16
        assert sock.send.call_count == 3
        for call in sock.send.call_args_list:
            assert call.args == (bytes(2),)
        sock.bind.assert_called_with(("10.2.0.2", 0))
        sock.connect.assert_called_with(("10.2.0.1", 5351))
        now.return_value += 30
        agent["reconcile"]()
        assert read_endpoint(agent) == (200, obs)
        now.return_value += 45
        assert read_endpoint(agent) == (503, {})
        agent["reconcile"]()
        assert agent["forwarding"].session != obs["session"]
        assert read_endpoint(agent) == (503, {})


@pytest.mark.parametrize(
    "reply",
    [
        REPLY[:-1],
        REPLY + bytes(1),
        bytes([1]) + REPLY[1:],
        bytes([0, 130]) + REPLY[2:],
        bytes([0, 128, 0, 2]) + REPLY[4:],
        REPLY[:8] + bytes([10, 0, 0, 1]),
        REPLY[:8] + bytes([224, 1, 1, 1]),
    ],
)
def test_bad_gateway_reply_is_unknown(agent, reply):
    with patch("socket.socket") as factory:
        factory.return_value.__enter__.return_value.recv.return_value = reply
        assert agent["observe_forwarding"](46156) is None


def test_missing_or_changed_forward_has_no_observation(agent):
    with patch("socket.socket") as factory:
        assert agent["observe_forwarding"](0) is None
        factory.assert_not_called()
        factory.return_value.__enter__.return_value.recv.return_value = REPLY
        assert agent["observe_forwarding"](46155) is None


def test_reacquisition_on_the_same_port_invalidates_immediately(agent):
    with patch("socket.socket") as factory, patch("time.monotonic") as now:
        factory.return_value.__enter__.return_value.recv.return_value = REPLY
        for t in (100, 130, 160):
            now.return_value = t
            agent["reconcile"]()
        status, obs = read_endpoint(agent)
        assert status == 200
        agent["generation"].return_value = 2
        assert read_endpoint(agent) == (503, {})
        agent["reconcile"]()
        assert agent["forwarding"].session != obs["session"]
        agent["fetch"] = MagicMock(side_effect=TimeoutError)
        with pytest.raises(TimeoutError):
            agent["reconcile"]()
        assert agent["forwarding"] is None
        assert agent["ports"] == (None, None, False)


@pytest.mark.parametrize(
    "reply",
    [
        {},
        {"port": None},
        {"port": False},
        {"port": -1},
        {"port": 65536},
        {"port": 0, "ports": [46156]},
    ],
)
def test_unreadable_api_is_not_zero(agent, reply):
    agent["fetch"] = lambda url: reply
    with pytest.raises((KeyError, ValueError)):
        agent["reconcile"]()
    assert agent["ports"] == (None, None, False)
    assert agent["forwarding"] is None


def test_zero_never_restarts_or_changes_listener(agent):
    agent["fetch"] = lambda url: {"port": 0, "ports": None, "listen_port": 40000}
    agent["qbit_bind"] = MagicMock()
    agent["reconcile"]()
    agent["qbit_bind"].assert_not_called()
    assert agent["ports"] == (0, 40000, False)
    assert read_endpoint(agent) == (503, {})


def test_sync_requires_readback_and_listener(agent):
    agent["qbit_preferences"] = MagicMock(
        side_effect=[prefs(40000), prefs(40000), prefs(40000), prefs()]
    )
    agent["qbit_bind"] = MagicMock()
    agent["observe_forwarding"] = MagicMock()
    agent["reconcile"]()
    agent["qbit_bind"].assert_called_once_with(46156)
    assert agent["ports"] == (46156, 40000, False)
    agent["listening"].return_value = False
    agent["reconcile"]()
    assert agent["ports"] == (46156, 46156, False)
    agent["observe_forwarding"].assert_not_called()


@pytest.mark.parametrize(
    "addr,state,expected",
    [
        ("0200020A", "0A", True),
        ("00000000", "0A", False),
        ("0100007F", "0A", False),
        ("0200020A", "01", False),
    ],
)
def test_listener_must_accept_on_tunnel(agent, addr, state, expected):
    def table(path):
        if path == "/proc/net/udp":
            return io.StringIO("header\n 0: 0200020A:B44C 00000000:0000 07\n")
        assert path == "/proc/net/tcp"
        return io.StringIO(f"header\n 0: {addr}:B44C 00000000:0000 {state}\n")

    with patch("builtins.open", side_effect=table):
        assert agent["real_listening"](46156) == expected


def test_challenge_required(agent):
    handler = MagicMock(path="/v1/forwarded-endpoint", headers={})
    agent["MetricsHandler"].do_GET(handler)
    handler.send_error.assert_called_once_with(400)


def test_public_ip_failure_does_not_change_up_metric(agent):
    agent["fetch"] = MagicMock(side_effect=[{"status": "running"}, TimeoutError])
    text = agent["metrics"]().decode()
    assert 'city="unknown"} 1\n' in text
    assert "gluetun_forwarded_port" not in text


@pytest.mark.parametrize(
    "initial",
    [
        "",
        "[Preferences]\nWebUI\\Port=8080\n[BitTorrent]\nSession\\Port=46156\n"
        "Session\\Interface=eth0\nSession\\InterfaceName=eth0\nSession\\InterfaceAddress=192.0.2.1\n",
    ],
)
def test_startup_pins_peers_before_app_launch(tmp_path, monkeypatch, initial):
    path = Path(__file__).parents[2] / "downloads/qbittorrent/deployment.yaml"
    init = yaml.safe_load(path.read_text())["spec"]["template"]["spec"][
        "initContainers"
    ]
    script = next(c for c in init if c["name"] == "seed-webui-auth")["args"][0]
    script = script.replace('"/config/qBittorrent"', repr(str(tmp_path)))
    monkeypatch.setenv("QBIT_WEBUI_USER", "test-user")
    monkeypatch.setenv("QBIT_WEBUI_PASS", "unit-test-only")
    conf = tmp_path / "qBittorrent.conf"
    conf.write_text(initial)
    for _ in range(2):
        exec(script, {})
        text = conf.read_text()
        assert text.count("[BitTorrent]") == text.count("[Preferences]") == 1
        assert (
            "[BitTorrent]\nSession\\Interface=tun0\nSession\\InterfaceName=tun0\nSession\\InterfaceAddress=\n"
            in text
        )
        assert "[Preferences]\nWebUI\\Username=test-user\n" in text
        assert "eth0" not in text and "192.0.2.1" not in text
        if initial:
            assert "Session\\Port=46156" in text and "WebUI\\Port=8080" in text


@pytest.mark.parametrize(
    "start",
    [
        prefs(40000),
        prefs(iface=""),
        prefs(iface="eth0"),
        prefs(random=True),
        prefs(address="192.0.2.1"),
    ],
)
def test_port_or_binding_drift_is_fixed_through_webui(agent, start):
    agent["qbit_preferences"] = MagicMock(side_effect=[start, prefs()])
    agent["observe_forwarding"] = MagicMock()
    with patch("urllib.request.urlopen") as send:
        agent["reconcile"]()
    send.assert_called_once()
    url, form = send.call_args.args
    assert url == "http://localhost:8080/api/v2/app/setPreferences"
    assert json.loads(parse_qs(form.decode())["json"][0]) == {
        "listen_port": 46156,
        "random_port": False,
        "current_network_interface": "tun0",
        "current_interface_address": "",
    }
    assert agent["ports"] == (46156, 46156, True)


@pytest.mark.parametrize("address,next_address", [("", "10.2.0.2"), ("10.2.0.2", "")])
def test_same_port_lost_sockets_repair_only_after_two_polls(
    agent, address, next_address
):
    agent["listening"].return_value = False
    agent["qbit_preferences"] = MagicMock(return_value=prefs(address=address))
    agent["qbit_bind"] = MagicMock()
    agent["observe_forwarding"] = MagicMock()
    with (
        patch("time.monotonic") as now,
        patch("socket.if_nametoindex"),
        patch("socket.socket"),
    ):
        now.return_value = 100
        agent["reconcile"]()
        agent["qbit_bind"].assert_not_called()
        now.return_value = 130
        agent["reconcile"]()
        agent["qbit_bind"].assert_called_once_with(46156, next_address)
        assert agent["ports"] == (46156, 46156, False)
        assert read_endpoint(agent) == (503, {})
        agent["observe_forwarding"].assert_not_called()
        for timestamp in (160, 190, 220):
            now.return_value = timestamp
            agent["reconcile"]()
        assert agent["qbit_bind"].call_count == 1
        assert "qbittorrent_listener_rebinds_total 1" in agent["metrics"]().decode()
        agent["listening"].return_value = True
        now.return_value = 250
        agent["reconcile"]()
        assert agent["ports"] == (46156, 46156, True)
        agent["observe_forwarding"].assert_called_once_with(46156)


def test_same_port_healthy_rotation_does_not_touch_preferences(agent):
    agent["qbit_bind"] = MagicMock()
    agent["observe_forwarding"] = MagicMock()
    for marker in (1, 2, 2):
        agent["generation"].return_value = marker
        agent["reconcile"]()
    agent["qbit_bind"].assert_not_called()
    assert agent["ports"] == (46156, 46156, True)


@pytest.mark.parametrize(
    "event", ["new_lease", "gap", "lease_race", "port_race", "returned"]
)
def test_no_rebind_on_unconfirmed_loss(agent, event):
    agent["listening"].return_value = False
    agent["qbit_bind"] = MagicMock()
    agent["observe_forwarding"] = MagicMock()
    with (
        patch("time.monotonic") as now,
        patch("socket.if_nametoindex"),
        patch("socket.socket"),
    ):
        now.return_value = 100
        agent["reconcile"]()
        now.return_value = 130
        if event == "new_lease":
            agent["generation"].return_value = 2
        if event == "gap":
            now.return_value = 180
        if event == "lease_race":
            agent["generation"].side_effect = [1, 2]
        if event == "port_race":
            agent["control_port"] = MagicMock(side_effect=[46156, 46157])
        if event == "returned":
            agent["listening"].side_effect = [False, True, True]
        agent["reconcile"]()
        agent["qbit_bind"].assert_not_called()


@pytest.mark.parametrize("udp", ["", "0100007F:B44C", "0200020A:B44D", "00000000:B44C"])
def test_tcp_alone_does_not_prove_udp_on_the_vpn(agent, udp):
    def table(path):
        if path == "/proc/net/tcp":
            return io.StringIO("header\n 0: 0200020A:B44C 00000000:0000 0A\n")
        assert path == "/proc/net/udp"
        return io.StringIO(
            "header\n" + (f" 0: {udp} 00000000:0000 07\n" if udp else "")
        )

    with patch("builtins.open", side_effect=table):
        assert not agent["real_listening"](46156)
