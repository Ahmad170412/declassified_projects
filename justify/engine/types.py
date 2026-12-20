"""Frozen event types emitted by the engine.

Everything downstream (``/filter``, ``/mapping``, the UI) consumes these and
nothing else. They are immutable and serialisable with :meth:`to_dict`, so a
replay produces identical bytes every time.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import ClassVar

IPPROTO_TCP = 6
IPPROTO_UDP = 17

_TRANSPORTS = {IPPROTO_TCP: "tcp", IPPROTO_UDP: "udp"}


@dataclass(frozen=True, slots=True)
class PacketEvent:
    """One decoded packet.

    ``ts`` is wall-clock seconds since the epoch, taken from the capture record
    (never from the host clock), so replay is deterministic. ``clock`` is
    capture-relative elapsed seconds, which is the monotonic axis consumers
    should use for timing and decay.
    """

    kind: ClassVar[str] = "packet"

    ts: float
    clock: float
    index: int
    caplen: int
    length: int
    truncated: bool
    malformed: bool = False

    src_mac: str | None = None
    dst_mac: str | None = None
    ethertype: int | None = None

    ip_version: int | None = None
    src_ip: str | None = None
    dst_ip: str | None = None
    ip_protocol: int | None = None

    src_port: int | None = None
    dst_port: int | None = None
    tcp_flags: int | None = None
    payload_len: int | None = None

    @property
    def transport(self) -> str | None:
        return _TRANSPORTS.get(self.ip_protocol)

    def to_dict(self) -> dict[str, object]:
        return {"kind": self.kind, **asdict(self)}


@dataclass(frozen=True, slots=True)
class HealthSnapshot:
    """Point-in-time view of engine counters. Never raises, always cheap."""

    kind: ClassVar[str] = "health"

    backend: str
    state: str
    source: str
    packets_seen: int
    bytes_seen: int
    decoder_errors: int
    dropped_events: int
    sink_errors: int
    kernel_dropped: int
    kernel_ifdropped: int
    duration: float
    pps: float
    error: str | None = None

    def to_dict(self) -> dict[str, object]:
        return {"kind": self.kind, **asdict(self)}
