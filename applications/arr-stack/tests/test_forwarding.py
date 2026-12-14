"""Offline checks for the exact Python shipped in the qBittorrent port-sync sidecar."""

import io
import json
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
import yaml


@pytest.fixture
def agent():
    path = Path(__file__).parents[1] / "base/qbittorrent/deployment.yaml"
    containers = yaml.safe_load(path.read_text())["spec"]["template"]["spec"][
        "containers"
    ]
    script = next(c for c in containers if c["name"] == "port-sync")["args"][0]
    compile(script, str(path), "exec")
    definitions, marker, _ = script.partition("# Metrics server in a daemon thread")
    assert marker
    ns = {}
    exec(definitions, ns)
    ns["control_port"] = lambda: 46156
    return ns


def read_endpoint(agent):
    handler = MagicMock(path="/v1/forwarded-endpoint", wfile=io.BytesIO())
    agent["MetricsHandler"].do_GET(handler)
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
        agent["forwarding"] = agent["observe_forwarding"](46156)
        assert read_endpoint(agent) == (200, {"ip": "212.92.104.235", "port": 46156})
        now.return_value += 45
        assert read_endpoint(agent) == (503, {})
        sock.bind.assert_called_once_with(("10.2.0.2", 0))
        sock.connect.assert_called_once_with(("10.2.0.1", 5351))
        sock.send.assert_called_once_with(bytes(2))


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
