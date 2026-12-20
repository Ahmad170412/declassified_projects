"""Deterministic capture fixtures for the JUSTIFY benchmark.

Nothing here is random: the same bytes and timestamps are produced every run,
so the numbers in ``docs/results.md`` are reproducible with one command::

    python benchmark/scorecard.py

The only exception is ``random_frames()``, which uses a fixed seed so the
never-raises property check is also reproducible.
"""

from __future__ import annotations

import random
import struct
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tests._frames import eth, ipv4, ipv6, mac, tcp, udp, write_pcap  # noqa: E402

T0 = 1_700_000_000.0
STEP = 0.01


def build_frames() -> list[tuple[float, bytes]]:
    """Ten hand-built frames covering every path the decoder claims to support."""

    bad_version = bytearray(eth(ipv4(udp(1, 2))))
    bad_version[14] = 0x65  # version 6 inside an IPv4-typed frame

    qinq = (
        mac("ff:ff:ff:ff:ff:ff")
        + mac("02:00:00:00:00:01")
        + struct.pack("!HHHHH", 0x88A8, 10, 0x8100, 20, 0x0800)
        + ipv4(tcp(80, 8080), proto=6)
    )

    cases: list[bytes] = [
        eth(ipv4(udp(5353, 5353, b"q"))),  # UDP / IPv4
        eth(ipv4(tcp(443, 50000, flags=0x02), proto=6)),  # TCP SYN
        eth(ipv4(tcp(1234, 443, flags=0x18, payload=b"x" * 16), proto=6)),
        eth(ipv6(udp(5353, 5353, b"q")), ethertype=0x86DD),  # UDP / IPv6
        eth(ipv4(udp(7, 7)), vlan_tci=42),  # 802.1Q
        qinq,  # QinQ: S-tag 0x88A8, C-tag 0x8100
        eth(ipv4(b"\x00" * 16, flags_frag=0x2000)),  # fragment: no ports
        eth(b"\x00\x01\x08\x00\x06\x04\x00\x01", ethertype=0x0806),  # ARP-ish
        b"\x01\x02\x03",  # short frame
        bytes(bad_version),  # bad IP version
    ]
    return [(T0 + i * STEP, frame) for i, frame in enumerate(cases)]


def random_frames(n: int = 1000, seed: int = 0) -> list[bytes]:
    """Fixed-seed noise for the 'decode never raises' property check.

    Half the frames are forced to an IPv4 ethertype and every seventh frame is
    truncated below the Ethernet header, so both the parse-error path and the
    short-frame path are actually exercised rather than merely available.
    """

    rng = random.Random(seed)
    out: list[bytes] = []
    for index in range(n):
        blob = bytearray(rng.randbytes(64))
        if index % 2 == 0:
            blob[12:14] = b"\x08\x00"
        if index % 7 == 0:
            blob = blob[: rng.randrange(1, 14)]
        out.append(bytes(blob))
    return out


def write_sample(path: Path | str) -> Path:
    """Write the committed sample pcap used by the CLI examples."""

    return write_pcap(Path(path), build_frames())
