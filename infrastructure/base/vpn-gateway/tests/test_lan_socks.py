"""Exercise SOCKS framing with a simulated upstream."""

import asyncio
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import AsyncMock, Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import lan_socks as socks  # noqa: E402


class Protocol(unittest.IsolatedAsyncioTestCase):
    async def exchange(self, payload, peer="192.168.1.5"):
        reader = asyncio.StreamReader()
        reader.feed_data(payload)
        reader.feed_eof()
        writer = Mock()
        writer.get_extra_info.return_value = (peer, 1234)
        remote = asyncio.StreamReader()
        remote.feed_data(b"HTTP/1.1 200 OK\r\n\r\n")
        remote.feed_eof()
        self.parent = Mock()
        with (
            patch.object(socks, "valid_login", lambda u, p: (u, p) == (b"u", b"p")),
            patch.dict(socks.os.environ, GLUETUN_SERVICE_HOST="gateway"),
            patch.object(
                asyncio,
                "open_connection",
                AsyncMock(return_value=(remote, self.parent)),
            ) as dial,
        ):
            await socks.handle(reader, writer)
            self.dial = dial
        return b"".join(call.args[0] for call in writer.write.call_args_list)

    async def test_status_is_aggregate_only(self):
        reader = asyncio.StreamReader()
        reader.feed_data(b"GET /stats HTTP/1.1\r\nHost: test\r\n\r\n")
        writer = Mock()
        writer.drain = AsyncMock()
        await socks.stats(reader, writer)
        body = writer.write.call_args.args[0].split(b"\r\n\r\n", 1)[1]
        data = json.loads(body)
        self.assertEqual(set(data), {"active", "total", "failed", "octets"})
        self.assertTrue(all(type(n) is int and n >= 0 for n in data.values()))

    async def test_connect(self):
        before = socks.COUNTERS.copy()
        login = b"\x05\x01\x02\x01\x01u\x01p"
        ok = b"\x05\x02\x01\x00"
        dest = b"\x03\x0bexample.org\x01\xbb"
        connect = login + b"\x05\x01\x00"
        self.assertEqual(await self.exchange(login, "10.0.0.1"), b"")
        self.assertEqual(await self.exchange(b"\x05\x01\x00"), b"\x05\xff")
        self.assertEqual(await self.exchange(login[:-1] + b"x"), b"\x05\x02\x01\x01")
        for target in [
            dest[:-2] + b"\x00\x16",
            b"\x01\x7f\x00\x00\x01",
            b"\x03\x07foo.lan",
            b"\x03\x07a\r\n.com",
        ]:
            self.assertEqual(
                await self.exchange(connect + target),
                ok + b"\x05\x02" + b"\x00\x01" + bytes(6),
            )
            self.dial.assert_not_called()
        self.assertEqual(
            await self.exchange(login + b"\x05\x03\x00" + dest),
            ok + b"\x05\x07" + b"\x00\x01" + bytes(6),
        )
        self.assertEqual(
            await self.exchange(connect + dest),
            ok + b"\x05" + b"\x00\x00\x01" + bytes(6),
        )
        self.dial.assert_awaited_once_with("gateway", 8080)
        self.parent.write.assert_called_once_with(
            b"CONNECT example.org:443 HTTP/1.1\r\nHost: example.org:443\r\n\r\n"
        )
        self.assertEqual(socks.COUNTERS["total"], before["total"] + 1)
        self.assertEqual(socks.COUNTERS["failed"], before["failed"] + 1)
        self.assertEqual(socks.COUNTERS["active"], 0)
