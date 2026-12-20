"""Event sinks.

A sink is anything with ``accept(event)``. The engine never lets a broken sink
stop capture: exceptions are counted in ``health.sink_errors`` and the packet
loop continues.
"""

from __future__ import annotations

import json
import queue
import sys
from pathlib import Path
from typing import IO, Any, Callable, Protocol

Event = Any  # narrowed once `/filter` types land on top of engine.types


class Sink(Protocol):
    def accept(self, event: Event) -> None: ...

    def close(self) -> None: ...


class NullSink:
    def accept(self, event: Event) -> None:
        return None

    def close(self) -> None:
        return None


class CallbackSink:
    def __init__(self, fn: Callable[[Event], None]) -> None:
        self._fn = fn

    def accept(self, event: Event) -> None:
        self._fn(event)

    def close(self) -> None:
        return None


class JsonlSink:
    """One JSON object per line, flushed per event so piping never stalls."""

    def __init__(self, target: IO[str] | Path | str = "-") -> None:
        self._owns_stream = False
        if target == "-":
            self._stream: IO[str] = sys.stdout
        elif isinstance(target, (str, Path)):
            self._stream = Path(target).open("w", encoding="utf-8")
            self._owns_stream = True
        else:
            self._stream = target

    def accept(self, event: Event) -> None:
        payload = event.to_dict() if hasattr(event, "to_dict") else event
        self._stream.write(json.dumps(payload, separators=(",", ":")))
        self._stream.write("\n")
        self._stream.flush()

    def close(self) -> None:
        if self._owns_stream:
            self._stream.close()


class QueueSink:
    """Bounded queue that drops the *oldest* event when full.

    Dropping newest would hide a burst that is already late; dropping oldest
    keeps the consumer looking at current traffic. Every drop increments
    ``dropped`` so it shows up in health.
    """

    def __init__(self, maxsize: int = 8192, on_drop: Callable[[], None] | None = None):
        self._queue: queue.Queue[Event] = queue.Queue(maxsize=maxsize)
        self._on_drop = on_drop
        self.dropped = 0
        self.closed = False

    def accept(self, event: Event) -> None:
        try:
            self._queue.put_nowait(event)
            return
        except queue.Full:
            pass
        try:
            self._queue.get_nowait()
        except queue.Empty:
            pass
        self.dropped += 1
        if self._on_drop is not None:
            self._on_drop()
        try:
            self._queue.put_nowait(event)
        except queue.Full:
            pass

    def get(self, timeout: float | None = None) -> Event:
        return self._queue.get(timeout=timeout)

    def drain(self, max_items: int = 1000) -> list[Event]:
        out: list[Event] = []
        while len(out) < max_items:
            try:
                out.append(self._queue.get_nowait())
            except queue.Empty:
                break
        return out

    def qsize(self) -> int:
        return self._queue.qsize()

    def close(self) -> None:
        self.closed = True
