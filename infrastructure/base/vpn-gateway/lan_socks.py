"""LAN-only RFC 1928 CONNECT adapter. The only upstream is Gluetun HTTP."""

import asyncio
import hmac
import ipaddress
import json
import os
from pathlib import Path
import re

LAN = ipaddress.ip_network("192.168.1.0/24")
LOGIN = Path("/login")
DOMAIN = re.compile(rb"(?:[a-z0-9-]{1,63}\.)+[a-z]{2,63}")
DENIED = {
    b"talos00",
    b"internal",
    b"local",
    b"localhost",
    b"lan",
    b"home",
    b"arpa",
    b"svc",
    b"cluster",
}
ACTIVE = set()
COUNTERS = dict(active=0, total=0, failed=0, octets=0)


async def stats(reader, writer):
    try:
        if await asyncio.wait_for(reader.readline(), 3) == b"GET /stats HTTP/1.1\r\n":
            await asyncio.wait_for(reader.readuntil(b"\r\n\r\n"), 3)
            body = json.dumps(COUNTERS).encode()
            writer.write(
                b"HTTP/1.1 200 OK\r\nContent-Type: application/json\r\nConnection: close\r\n\r\n"
                + body
            )
            await writer.drain()
    except (
        OSError,
        ValueError,
        asyncio.IncompleteReadError,
        asyncio.LimitOverrunError,
    ):
        pass
    finally:
        writer.close()


def valid_login(user, password):
    directory = (LOGIN / "..data").resolve(strict=True)
    return bool(
        user
        and password
        and hmac.compare_digest(user, (directory / "username").read_bytes())
        and hmac.compare_digest(password, (directory / "password").read_bytes())
    )


async def field(reader):
    return await reader.readexactly((await reader.readexactly(1))[0])


async def authenticate(reader, writer):
    if await reader.readexactly(1) != b"\x05" or 2 not in await field(reader):
        writer.write(b"\x05\xff")
        return False
    writer.write(b"\x05\x02")
    if await reader.readexactly(1) != b"\x01" or not valid_login(
        await field(reader), await field(reader)
    ):
        COUNTERS["failed"] += 1
        writer.write(b"\x01\x01")
        return False
    writer.write(b"\x01\x00")
    return True


async def destination(reader, kind):
    if kind == 3:
        name = (await field(reader)).lower()
        if DOMAIN.fullmatch(name) and name.split(b".")[-1] not in DENIED:
            return name
    elif kind in (1, 4):
        ip = ipaddress.ip_address(await reader.readexactly(4 if kind == 1 else 16))
        if ip.is_global and not ip.is_multicast and not ip.is_reserved:
            return (str(ip) if kind == 1 else f"[{ip}]").encode()
    return None


def reply(writer, status):
    writer.write(bytes([5, status, 0, 1]) + bytes(6))


async def relay(reader, writer):
    while data := await asyncio.wait_for(reader.read(32768), 3600):
        COUNTERS["octets"] += len(data)
        writer.write(data)
        await writer.drain()


async def handle(reader, writer):
    upstream = None
    tasks = []
    try:
        if (
            len(ACTIVE) >= 128
            or ipaddress.ip_address(writer.get_extra_info("peername")[0]) not in LAN
        ):
            return
        ACTIVE.add(writer)
        async with asyncio.timeout(20):
            if not await authenticate(reader, writer):
                return
            version, command, reserved, kind = await reader.readexactly(4)
            if (version, command, reserved) != (5, 1, 0):
                return reply(writer, 7)
            host = await destination(reader, kind)
            if not host:
                return reply(writer, 2)
            port = int.from_bytes(await reader.readexactly(2), "big")
            if port not in (80, 443):
                return reply(writer, 2)
            target = host + b":" + str(port).encode()
            remote, upstream = await asyncio.open_connection(
                os.environ["GLUETUN_SERVICE_HOST"], 8080
            )
            upstream.write(
                b"CONNECT " + target + b" HTTP/1.1\r\nHost: " + target + b"\r\n\r\n"
            )
            header = await remote.readuntil(b"\r\n\r\n")
            if not re.match(rb"HTTP/1\.[01] 200 ", header):
                return reply(writer, 5)
            reply(writer, 0)
        tasks = [
            asyncio.create_task(relay(reader, upstream)),
            asyncio.create_task(relay(remote, writer)),
        ]
        COUNTERS["active"] += 1
        COUNTERS["total"] += 1
        await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
    except (OSError, asyncio.IncompleteReadError, asyncio.LimitOverrunError):
        pass
    finally:
        ACTIVE.discard(writer)
        writer.close()
        if upstream:
            upstream.close()
        if tasks:
            COUNTERS["active"] -= 1
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)


async def main():
    server = await asyncio.start_server(handle, "0.0.0.0", 1080)
    counters = await asyncio.start_server(stats, "0.0.0.0", 9095, limit=4096)
    async with server, counters:
        await server.serve_forever()


if __name__ == "__main__":
    asyncio.run(main())
