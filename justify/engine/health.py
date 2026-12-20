"""Mutable counters behind :meth:`engine.Engine.health`.

The rule for this module: every packet we fail to deliver or decode is counted.
Silent loss is a bug, so there is no path that discards work without touching a
field here.
"""

from __future__ import annotations

import time
from dataclasses import dataclass

from .types import HealthSnapshot


@dataclass(slots=True)
class Counters:
    packets_seen: int = 0
    bytes_seen: int = 0
    decoder_errors: int = 0
    dropped_events: int = 0
    sink_errors: int = 0
    kernel_dropped: int = 0  # libpcap ps_drop (P1)
    kernel_ifdropped: int = 0  # libpcap ps_ifdrop (P1)

    started_at: float | None = None  # wall clock
    finished_at: float | None = None  # wall clock
    started_mono: float | None = None  # time.monotonic
    finished_mono: float | None = None


def begin(c: Counters) -> None:
    c.started_at = time.time()
    c.started_mono = time.monotonic()


def finish(c: Counters) -> None:
    c.finished_at = time.time()
    c.finished_mono = time.monotonic()


def snapshot(
    c: Counters, *, backend: str, state: str, source: str, error: str | None = None
) -> HealthSnapshot:
    if c.started_mono is None:
        duration = 0.0
    else:
        end = c.finished_mono if c.finished_mono is not None else time.monotonic()
        duration = max(end - c.started_mono, 0.0)
    pps = c.packets_seen / duration if duration > 0 else 0.0
    return HealthSnapshot(
        backend=backend,
        state=state,
        source=source,
        packets_seen=c.packets_seen,
        bytes_seen=c.bytes_seen,
        decoder_errors=c.decoder_errors,
        dropped_events=c.dropped_events,
        sink_errors=c.sink_errors,
        kernel_dropped=c.kernel_dropped,
        kernel_ifdropped=c.kernel_ifdropped,
        duration=round(duration, 6),
        pps=round(pps, 3),
        error=error,
    )
