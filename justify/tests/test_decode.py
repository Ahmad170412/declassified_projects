"""Decoder tests: correct fields, and never a traceback on bad input."""

from __future__ import annotations

import os
import struct

from tests._frames import eth, ipv4, ipv6, mac, tcp, udp

from engine.decode import decode


def dec(frame: bytes, caplen: int | None = None, original_len: int | None = None):
    return decode(
        frame,
        ts=1.0,
        clock=0.0,
        index=0,
        caplen=caplen,
        original_len=original_len,
    )


def test_udp_over_ipv4():
    frame = eth(ipv4(udp(1234, 443, b"hello")))
    ev = dec(frame)
    assert ev.malformed is False
    assert ev.src_mac == "02:00:00:00:00:01"
    assert ev.dst_mac == "ff:ff:ff:ff:ff:ff"
    assert ev.ethertype == 0x0800
    assert ev.ip_version == 4
    assert (ev.src_ip, ev.dst_ip) == ("10.0.0.1", "10.0.0.2")
    assert ev.ip_protocol == 17
    assert ev.transport == "udp"
    assert (ev.src_port, ev.dst_port) == (1234, 443)
    assert ev.payload_len == 5


def test_tcp_flags_and_payload_len():
    frame = eth(ipv4(tcp(443, 50000, flags=0x12, payload=b"x" * 10), proto=6))
    ev = dec(frame)
    assert ev.transport == "tcp"
    assert ev.tcp_flags == 0x12
    assert ev.payload_len == 10


def test_udp_over_ipv6():
    frame = eth(ipv6(udp(5353, 5353, b"q")), ethertype=0x86DD)
    ev = dec(frame)
    assert ev.ip_version == 6
    assert (ev.src_ip, ev.dst_ip) == ("fe80::1", "fe80::2")
    assert (ev.src_port, ev.dst_port) == (5353, 5353)
    assert ev.payload_len == 1


def test_vlan_tagged_udp_is_decoded():
    frame = eth(ipv4(udp(1, 2)), vlan_tci=42)
    ev = dec(frame)
    assert ev.ethertype == 0x0800  # effective type, tag peeled
    assert (ev.src_port, ev.dst_port) == (1, 2)


def test_non_ip_ethertype_is_not_malformed():
    frame = eth(b"\x00\x01\x08\x00\x06\x04\x00\x01", ethertype=0x0806)  # ARP-ish
    ev = dec(frame)
    assert ev.ethertype == 0x0806
    assert ev.ip_version is None
    assert ev.src_mac is not None
    assert ev.malformed is False


def test_ipv4_fragment_has_no_ports():
    frame = eth(ipv4(b"\x00" * 16, flags_frag=0x2000))
    ev = dec(frame)
    assert ev.src_ip == "10.0.0.1"
    assert ev.src_port is None
    assert ev.malformed is False


def test_short_frame_is_malformed_not_fatal():
    ev = dec(b"\x01\x02\x03")
    assert ev.malformed is True
    assert ev.src_mac is None


def test_truncated_capture_is_flagged():
    frame = eth(ipv4(udp(1, 2, b"payload")))
    ev = dec(frame[:20], caplen=20, original_len=len(frame))
    assert ev.truncated is True
    assert ev.length == len(frame)


def test_invalid_ip_version_is_malformed():
    frame = eth(ipv4(b"", proto=6))
    broken = bytearray(frame)
    broken[14] = 0x65  # version 6 in an IPv4-typed frame
    ev = dec(bytes(broken))
    assert ev.malformed is True


def test_truncated_tcp_header_is_malformed():
    frame = eth(ipv4(tcp(), proto=6))
    ev = dec(frame[:38])  # cuts inside the TCP header
    assert ev.malformed is True


def test_never_raises_on_random_bytes():
    for _ in range(200):
        blob = os.urandom(64)
        ev = dec(blob, caplen=len(blob), original_len=len(blob))
        assert ev.index == 0


def test_qinq_double_vlan_tags_are_peeled():
    head = mac("ff:ff:ff:ff:ff:ff") + mac("02:00:00:00:00:01")
    tags = struct.pack("!HHHHH", 0x88A8, 10, 0x8100, 20, 0x0800)
    ev = dec(head + tags + ipv4(udp(1, 2)))
    assert ev.malformed is False
    assert ev.ethertype == 0x0800
    assert (ev.src_port, ev.dst_port) == (1, 2)


def test_vlan_tag_without_inner_type_is_malformed_not_fatal():
    head = mac("ff:ff:ff:ff:ff:ff") + mac("02:00:00:00:00:01")
    ev = dec(head + struct.pack("!H", 0x8100))
    assert ev.malformed is True
    assert ev.ethertype == 0x8100


def test_ipv6_extension_header_is_not_followed():
    # Documented limitation: a non-TCP/UDP next header is reported, not walked.
    frame = eth(ipv6(b"\x00" * 8, next_header=43), ethertype=0x86DD)
    ev = dec(frame)
    assert ev.malformed is False
    assert ev.ip_version == 6
    assert ev.ip_protocol == 43
    assert ev.transport is None
    assert ev.src_port is None
