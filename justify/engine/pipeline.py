"""The engine: pull packets from a capture source, decode, fan out to sinks.

Design notes
------------
* One blocking loop, one decode call per packet. No asyncio, no thread pool:
  packet order and event determinism matter more than parallelism here.
* Sinks are isolated. A raising sink is counted, never propagated.
* ``ts`` comes from the capture record and ``clock`` is derived from it, so the
  same pcap always yields the same stream (tested).
"""

from __future__ import annotations

import threading
from typing import Callable

from . import health as health_mod
from .capture import CaptureError, PcapFileReader
from .config import CaptureConfig
from .decode import decode
from .health import Counters
from .sinks import CallbackSink, QueueSink, Sink
from .types import HealthSnapshot, PacketEvent

STATE_IDLE = "idle"
STATE_RUNNING = "running"
STATE_FINISHED = "finished"
STATE_STOPPED = "stopped"
STATE_ERROR = "error"


class Engine:
    def __init__(self, config: CaptureConfig, *sinks: Sink) -> None:
        config.validate()
        self.config = config
        self._counters = Counters()
        self._sinks: list[Sink] = list(sinks)
        self._state = STATE_IDLE
        self._backend = "none"
        self._error: str | None = None
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._t0: float | None = None

    # -- wiring ---------------------------------------------------------

    def add_sink(self, sink: Sink) -> Sink:
        self._sinks.append(sink)
        return sink

    def subscribe(self, fn: Callable[[PacketEvent], None]) -> Callable[[], None]:
        """Register a push callback; returns an unsubscribe function."""

        sink = CallbackSink(fn)
        self._sinks.append(sink)

        def unsubscribe() -> None:
            try:
                self._sinks.remove(sink)
            except ValueError:
                pass

        return unsubscribe

    def attach_queue(self, maxsize: int | None = None) -> QueueSink:
        """Attach a bounded drop-oldest queue for consumers that pull."""

        qs = QueueSink(
            self.config.queue_max if maxsize is None else maxsize,
            on_drop=self._note_dropped_event,
        )
        self._sinks.append(qs)
        return qs

    def _note_dropped_event(self) -> None:
        self._counters.dropped_events += 1

    # -- lifecycle ------------------------------------------------------

    @property
    def state(self) -> str:
        return self._state

    @property
    def backend(self) -> str:
        return self._backend

    def health(self) -> HealthSnapshot:
        return health_mod.snapshot(
            self._counters,
            backend=self._backend,
            state=self._state,
            source=self.config.source,
            error=self._error,
        )

    def start(self) -> None:
        """Run in a background thread (for the Flask process later)."""

        if self._thread is not None and self._thread.is_alive():
            raise RuntimeError("engine is already running")
        self._stop.clear()
        self._thread = threading.Thread(target=self._run_guarded, name="engine", daemon=True)
        self._thread.start()

    def stop(self, timeout: float = 5.0) -> None:
        self._stop.set()
        thread = self._thread
        if thread is not None:
            thread.join(timeout=timeout)

    def _run_guarded(self) -> None:
        try:
            self.run()
        except Exception as exc:  # already recorded in run(); keeps the thread quiet
            self._error = f"{type(exc).__name__}: {exc}"
            self._state = STATE_ERROR

    def run(self) -> int:
        """Blocking capture loop. Returns the number of packets processed."""

        cfg = self.config
        health_mod.begin(self._counters)
        processed = 0

        try:
            if cfg.pcap_path is None:
                raise CaptureError(
                    "live capture lands in P1: pass --pcap <file> for now "
                    f"(requested interface {cfg.iface!r})"
                )
            self._backend = "pcap-file"
            self._state = STATE_RUNNING
            with PcapFileReader(cfg.pcap_path) as reader:
                for pkt in reader:
                    if self._stop.is_set():
                        self._state = STATE_STOPPED
                        break
                    if cfg.limit is not None and processed >= cfg.limit:
                        break
                    self._process(pkt.data, pkt.ts, pkt.index, pkt.caplen, pkt.original_len)
                    processed += 1
            if self._state == STATE_RUNNING:
                self._state = STATE_FINISHED
            return processed
        except Exception as exc:
            self._state = STATE_ERROR
            self._error = f"{type(exc).__name__}: {exc}"
            raise
        finally:
            health_mod.finish(self._counters)
            self._close_sinks()

    def _process(
        self, data: bytes, ts: float, index: int, caplen: int, original_len: int
    ) -> None:
        if self._t0 is None:
            self._t0 = ts
        event = decode(
            data,
            ts=ts,
            clock=ts - self._t0,
            index=index,
            caplen=caplen,
            original_len=original_len,
        )
        c = self._counters
        c.packets_seen += 1
        c.bytes_seen += max(original_len, 0)
        if event.malformed:
            c.decoder_errors += 1
        self._emit(event)

    def _emit(self, event: PacketEvent) -> None:
        for sink in self._sinks:
            try:
                sink.accept(event)
            except Exception:
                self._counters.sink_errors += 1

    def _close_sinks(self) -> None:
        for sink in self._sinks:
            try:
                sink.close()
            except Exception:
                self._counters.sink_errors += 1
