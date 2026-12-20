"""Frame builders and pcap writing for tests.

Hand-built on purpose: no scapy needed to run the suite, and every byte is
visible in the test that uses it.
"""

from __future__ import annotations

import socket
import struct
from pathlib import Path


def mac(text: str) -> bytes:
    parts = text.split(":")
    assert len(parts) == 6
    return bytes(int(p, 16) for p in parts)


def eth(
    payload: bytes = b"",
    *,
    dst: str = "ff:ff:ff:ff:ff:ff",
    src: str = "02:00:00:00:00:01",
    ethertype: int = 0x0800,
    vlan_tci: int | None = None,
) -> bytes:
    head = mac(dst) + mac(src)
    if vlan_tci is not None:
        return head + struct.pack("!HHH", 0x8100, vlan_tci, ethertype) + payload
    return head + struct.pack("!H", ethertype) + payload


def ipv4(
    payload: bytes = b"",
    *,
    src: str = "10.0.0.1",
    dst: str = "10.0.0.2",
    proto: int = 17,
    ttl: int = 64,
    ident: int = 7,
    flags_frag: int = 0,
) -> bytes:
    header = struct.pack(
        "!BBHHHBBH4s4s",
        0x45,
        0,
        20 + len(payload),
        ident,
        flags_frag,
        ttl,
        proto,
        0,
        socket.inet_aton(src),
        socket.inet_aton(dst),
    )
    return header + payload


def ipv6(
    payload: bytes = b"",
    *,
    src: str = "fe80::1",
    dst: str = "fe80::2",
    next_header: int = 17,
    hop_limit: int = 64,
) -> bytes:
    header = struct.pack("!IHBB", 6 << 28, len(payload), next_header, hop_limit)
    return header + socket.inet_pton(socket.AF_INET6, src) + socket.inet_pton(
        socket.AF_INET6, dst
    ) + payload


def udp(src_port: int = 5353, dst_port: int = 5353, payload: bytes = b"") -> bytes:
    return struct.pack("!HHHH", src_port, dst_port, 8 + len(payload), 0) + payload


def tcp(
    src_port: int = 443,
    dst_port: int = 50000,
    *,
    flags: int = 0x18,
    payload: bytes = b"",
    data_offset: int = 5,
) -> bytes:
    return (
        struct.pack(
            "!HHIIBBHHH",
            src_port,
            dst_port,
            1,
            0,
            data_offset << 4,
            flags,
            65535,
            0,
            0,
        )
        + payload
    )


def write_pcap(
    path: Path,
    packets: list[tuple[float, bytes]],
    *,
    nanosecond: bool = False,
    big_endian: bool = False,
    snaplen: int = 65535,
    linktype: int = 1,
) -> Path:
    endian = ">" if big_endian else "<"
    magic = 0xA1B23C4D if nanosecond else 0xA1B2C3D4
    with Path(path).open("wb") as fh:
        fh.write(struct.pack(endian + "IHHiIII", magic, 2, 4, 0, 0, snaplen, linktype))
        divisor = 1_000_000_000 if nanosecond else 1_000_000
        for ts, data in packets:
            whole = int(ts)
            frac = int(round((ts - whole) * divisor))
            fh.write(struct.pack(endian + "IIII", whole, frac, len(data), len(data)))
            fh.write(data)
    return Path(path)
