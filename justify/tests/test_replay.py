"""Replay tests: end-to-end engine behaviour over pcap files."""

from __future__ import annotations

import json
import struct

import pytest
from tests._frames import eth, ipv4, udp, write_pcap

from engine import CaptureConfig, CaptureError, Engine, PcapFileReader
from engine.capture import LINKTYPE_ETHERNET
from engine.sinks import JsonlSink


def sample_frames(n: int = 3) -> list[tuple[float, bytes]]:
    return [
        (1700000000.0 + i, eth(ipv4(udp(1000 + i, 443, b"x"), src=f"10.0.0.{i + 1}")))
        for i in range(n)
    ]


def test_replay_emits_ordered_events(tmp_path):
    path = write_pcap(tmp_path / "a.pcap", sample_frames(3))
    seen = []
    engine = Engine(CaptureConfig(pcap_path=path))
    engine.subscribe(seen.append)
    count = engine.run()

    assert count == 3
    assert [e.index for e in seen] == [0, 1, 2]
    assert [e.src_ip for e in seen] == ["10.0.0.1", "10.0.0.2", "10.0.0.3"]
    assert seen[0].clock == 0.0
    assert seen[2].clock == pytest.approx(2.0)
    assert engine.health().state == "finished"


def test_replay_is_deterministic(tmp_path):
    src = write_pcap(tmp_path / "b.pcap", sample_frames(5))
    outputs = []
    for name in ("one.jsonl", "two.jsonl"):
        out = tmp_path / name
        Engine(CaptureConfig(pcap_path=src), JsonlSink(out)).run()
        outputs.append(out.read_bytes())
    assert outputs[0] == outputs[1]
    assert len(outputs[0].splitlines()) == 5


def test_limit_stops_early(tmp_path):
    path = write_pcap(tmp_path / "c.pcap", sample_frames(10))
    assert Engine(CaptureConfig(pcap_path=path, limit=4)).run() == 4


def test_jsonl_shape(tmp_path):
    path = write_pcap(tmp_path / "d.pcap", sample_frames(1))
    out = tmp_path / "out.jsonl"
    Engine(CaptureConfig(pcap_path=path), JsonlSink(out)).run()
    row = json.loads(out.read_text().strip())
    assert row["kind"] == "packet"
    assert row["src_port"] == 1000
    assert row["dst_port"] == 443
    assert "transport" not in row  # property, not a serialised field


def test_big_endian_and_nanosecond_files(tmp_path):
    frames = [(1700000001.123456789, eth(ipv4(udp(5, 6))))]
    path = write_pcap(tmp_path / "be.pcap", frames, big_endian=True, nanosecond=True)
    events = []
    engine = Engine(CaptureConfig(pcap_path=path))
    engine.subscribe(events.append)
    engine.run()
    assert events[0].ts == pytest.approx(1700000001.123456789, abs=1e-9)


def test_pcapng_is_rejected_clearly(tmp_path):
    path = tmp_path / "ng.pcap"
    path.write_bytes(struct.pack("<I", 0x0A0D0D0A) + b"\x00" * 60)
    with pytest.raises(CaptureError, match="pcapng"):
        PcapFileReader(path)


def test_truncated_file_is_rejected(tmp_path):
    path = write_pcap(tmp_path / "t.pcap", sample_frames(2))
    raw = path.read_bytes()
    path.write_bytes(raw[:-4])
    with pytest.raises(CaptureError, match="truncated"):
        list(PcapFileReader(path))


def test_unsupported_linktype_is_rejected(tmp_path):
    path = write_pcap(tmp_path / "l.pcap", [], linktype=113)  # SLL
    with pytest.raises(CaptureError, match="link type"):
        PcapFileReader(path)


def test_ethernet_linktype_constant_matches(tmp_path):
    path = write_pcap(tmp_path / "e.pcap", sample_frames(1))
    assert PcapFileReader(path).linktype == LINKTYPE_ETHERNET


def test_queue_drop_oldest_is_counted(tmp_path):
    path = write_pcap(tmp_path / "q.pcap", sample_frames(5))
    engine = Engine(CaptureConfig(pcap_path=path))
    qs = engine.attach_queue(maxsize=2)
    engine.run()
    assert qs.qsize() == 2
    assert [e.index for e in qs.drain()] == [3, 4]
    assert engine.health().dropped_events == 3


def test_broken_sink_does_not_stop_capture(tmp_path):
    path = write_pcap(tmp_path / "s.pcap", sample_frames(3))

    class Boom:
        def accept(self, event):
            raise RuntimeError("sink is broken")

        def close(self):
            pass

    seen = []
    engine = Engine(CaptureConfig(pcap_path=path), Boom())
    engine.subscribe(seen.append)
    assert engine.run() == 3
    assert len(seen) == 3
    assert engine.health().sink_errors == 3


def test_live_capture_points_at_p1():
    with pytest.raises(CaptureError, match="P1"):
        Engine(CaptureConfig(iface="en0")).run()


def test_config_requires_a_source():
    with pytest.raises(ValueError, match="no capture source"):
        Engine(CaptureConfig())


def test_modified_pcap_big_endian_is_rejected_clearly(tmp_path):
    path = tmp_path / "mod-be.pcap"
    path.write_bytes(struct.pack(">I", 0xA1B2CD34) + b"\x00" * 60)
    with pytest.raises(CaptureError, match="modified pcap"):
        PcapFileReader(path)
