"""Hand-rolled L2/L3/L4 decoding.

Why not a packet library: a generic packet object builds a class hierarchy and a
dict of layers for every frame. We only need a handful of fields, so we read them
directly from the buffer. Test fixtures are likewise hand-built with ``struct``;
the engine has no third-party dependencies at all.

Contract: :func:`decode` never raises. Anything unreadable comes back as a
``PacketEvent`` with ``malformed=True`` and the fields we did manage to parse.
"""

from __future__ import annotations

import socket

from .types import IPPROTO_TCP, IPPROTO_UDP, PacketEvent

ETHERTYPE_IPV4 = 0x0800
ETHERTYPE_IPV6 = 0x86DD
ETHERTYPE_VLAN = 0x8100
ETHERTYPE_QINQ = 0x88A8
ETHERTYPE_QINQ_OLD = 0x9100

_VLAN_TYPES = (ETHERTYPE_VLAN, ETHERTYPE_QINQ, ETHERTYPE_QINQ_OLD)
_MAX_VLAN_TAGS = 2
_ETH_HEADER = 14


def _mac(raw: bytes) -> str:
    return ":".join(f"{b:02x}" for b in raw)


def _u8(buf: bytes, off: int) -> int | None:
    return buf[off] if 0 <= off < len(buf) else None


def _u16(buf: bytes, off: int) -> int | None:
    if off < 0 or off + 2 > len(buf):
        return None
    return (buf[off] << 8) | buf[off + 1]


def _ipv4_str(raw: bytes) -> str:
    return socket.inet_ntoa(raw)


def _ipv6_str(raw: bytes) -> str:
    return socket.inet_ntop(socket.AF_INET6, raw)


def decode(
    frame: bytes,
    *,
    ts: float,
    clock: float,
    index: int,
    caplen: int | None = None,
    original_len: int | None = None,
) -> PacketEvent:
    caplen = len(frame) if caplen is None else caplen
    length = caplen if original_len is None else original_len
    fields: dict[str, object] = {
        "ts": ts,
        "clock": clock,
        "index": index,
        "caplen": caplen,
        "length": length,
        "truncated": caplen < length,
    }
    try:
        _decode_into(fields, frame)
    except Exception:  # belt and braces: bad input must never stop capture
        fields["malformed"] = True
    return PacketEvent(**fields)  # type: ignore[arg-type]


def _decode_into(f: dict[str, object], frame: bytes) -> None:
    if len(frame) < _ETH_HEADER:
        f["malformed"] = True
        return

    f["dst_mac"] = _mac(frame[0:6])
    f["src_mac"] = _mac(frame[6:12])
    ethertype = _u16(frame, 12)
    off = _ETH_HEADER

    # Peel 802.1Q tags so VLAN-tagged traffic is not a blind spot. `ethertype`
    # reports the effective (innermost) type.
    tags = 0
    while ethertype in _VLAN_TYPES:
        if tags >= _MAX_VLAN_TAGS:
            break
        inner = _u16(frame, off + 2)
        if inner is None:
            f["ethertype"] = ethertype
            f["malformed"] = True
            return
        tags += 1
        off += 4
        ethertype = inner

    f["ethertype"] = ethertype

    if ethertype == ETHERTYPE_IPV4:
        _decode_ipv4(f, frame, off)
    elif ethertype == ETHERTYPE_IPV6:
        _decode_ipv6(f, frame, off)


def _decode_ipv4(f: dict[str, object], buf: bytes, off: int) -> None:
    f["ip_version"] = 4
    if off + 20 > len(buf):
        f["malformed"] = True
        return
    vihl = buf[off]
    if vihl >> 4 != 4:
        f["malformed"] = True
        return
    ihl = (vihl & 0x0F) * 4
    if ihl < 20 or off + ihl > len(buf):
        f["malformed"] = True
        return

    total_len = _u16(buf, off + 2) or 0
    flags_frag = _u16(buf, off + 6) or 0
    proto = buf[off + 9]

    f["ip_protocol"] = proto
    f["src_ip"] = _ipv4_str(buf[off + 12 : off + 16])
    f["dst_ip"] = _ipv4_str(buf[off + 16 : off + 20])

    # Fragments are P2. MF or a non-zero offset means we cannot read transport
    # headers here, so report the IP layer and leave ports None.
    if flags_frag & 0x2000 or flags_frag & 0x1FFF:
        return

    end = off + total_len if total_len else len(buf)
    if end > len(buf):
        end = len(buf)  # capture cut short; `truncated` already flags this
    _decode_transport(f, buf, proto, off + ihl, end)


def _decode_ipv6(f: dict[str, object], buf: bytes, off: int) -> None:
    f["ip_version"] = 6
    if off + 40 > len(buf):
        f["malformed"] = True
        return
    if buf[off] >> 4 != 6:
        f["malformed"] = True
        return

    payload_len = _u16(buf, off + 4) or 0
    next_header = buf[off + 6]

    f["ip_protocol"] = next_header
    f["src_ip"] = _ipv6_str(buf[off + 8 : off + 24])
    f["dst_ip"] = _ipv6_str(buf[off + 24 : off + 40])

    start = off + 40
    end = start + payload_len if payload_len else len(buf)
    if end > len(buf):
        end = len(buf)
    _decode_transport(f, buf, next_header, start, end)


def _decode_transport(
    f: dict[str, object], buf: bytes, proto: int, start: int, end: int
) -> None:
    if proto == IPPROTO_TCP:
        if start + 20 > len(buf) or start + 20 > end:
            f["malformed"] = True
            return
        data_off = (buf[start + 12] >> 4) * 4
        if data_off < 20:
            f["malformed"] = True
            return
        f["src_port"] = _u16(buf, start)
        f["dst_port"] = _u16(buf, start + 2)
        f["tcp_flags"] = buf[start + 13]
        f["payload_len"] = max(end - (start + data_off), 0)
    elif proto == IPPROTO_UDP:
        if start + 8 > len(buf) or start + 8 > end:
            f["malformed"] = True
            return
        udp_len = _u16(buf, start + 4) or 0
        f["src_port"] = _u16(buf, start)
        f["dst_port"] = _u16(buf, start + 2)
        f["payload_len"] = max(udp_len - 8, 0) if udp_len else max(end - start - 8, 0)
