# Architecture

JUSTIFY is a single-pass, dependency-free capture engine. It turns frames from a
classic pcap file into immutable events and fans them out to sinks. The design
is deliberately boring: packet order and deterministic replay matter more than
parallelism, and every failure is counted rather than swallowed.

## System overview

```
pcap file ──► PcapFileReader ──► decode() ──► PacketEvent ──┬─► JsonlSink
  (P0)          (iter packets)   (L2/L3/L4)   (frozen)      ├─► QueueSink
                      │               │                    ├─► CallbackSink
                      │               └──► Counters         └─► NullSink
                      │                       │
                      └──► CapturedPacket      └──► HealthSnapshot
```

Two boundaries are intentional:

- **Capture knows nothing about meaning.** `PcapFileReader` yields
  `CapturedPacket(ts, caplen, original_len, data, index)` and nothing else.
- **Decode knows nothing about services or people.** It emits fields only:
  MACs, ethertype, IP version/addresses/protocol, ports, TCP flags, payload
  length. There is no detection or attribution code anywhere in the engine.

## Module map

| File | Responsibility |
|---|---|
| `engine/capture.py` | Classic pcap reader; both byte orders, µs/ns timestamps, Ethernet linktype |
| `engine/decode.py` | Hand-rolled Ethernet → VLAN/QinQ → IPv4/IPv6 → TCP/UDP decode |
| `engine/types.py` | Frozen `PacketEvent` and `HealthSnapshot` with `to_dict()` |
| `engine/pipeline.py` | `Engine`: blocking loop, lifecycle, sink fan-out, stop event |
| `engine/sinks.py` | Null, callback, JSONL, bounded drop-oldest queue |
| `engine/health.py` | Mutable counters and point-in-time snapshots |
| `engine/config.py` | Plain `CaptureConfig` dataclass plus env-var constructor |
| `engine/__main__.py` | Headless CLI |

## Capture path

`PcapFileReader` accepts only classic libpcap files. It supports both byte
orders and microsecond/nanosecond timestamp resolutions. It rejects, with a
clear message rather than garbage:

- pcapng — "write a classic pcap instead (tcpdump -w out.pcap)"
- modified pcap format, in either byte order
- link types other than Ethernet (1)
- files truncated mid-header or mid-packet, and implausible record lengths

Live capture is P1 and is not implemented. `Engine.run()` raises a `CaptureError`
pointing at P1 if given an interface instead of a pcap path.

## Decode path

`decode()` never raises. It builds a field dict, calls `_decode_into` inside a
`try`, and returns `PacketEvent(malformed=True, ...)` on any exception.

1. Require at least 14 bytes for the Ethernet header; record both MACs.
2. Peel up to two 802.1Q / QinQ tags; `ethertype` reports the innermost type.
3. IPv4: validate version and IHL, record addresses and protocol, skip transport
   on fragments (MF bit or non-zero offset) — ports stay `None`.
4. IPv6: validate version, record addresses and next-header, then attempt TCP
   or UDP. Extension headers are not followed: a non-TCP/UDP next header is
   reported as `ip_protocol` with no ports, not an error.
5. TCP: ports, flags, and payload length from data offset. UDP: ports and
   payload length from the UDP length field.
6. Anything unreadable sets `malformed=True` and keeps whatever fields parsed.

`ts` is taken from the capture record and `clock` is `ts - t0` of the first
packet in the run. Neither uses the host clock, which is what makes replay
deterministic.

## Pipeline and lifecycle

`Engine` runs one blocking loop in the calling thread, or in a daemon thread via
`start()`. States: `idle → running → finished`; or `stopped` on `stop()`, or
`error` on an unhandled exception. `run()` returns the processed packet count.

Sinks are isolated: a raising `accept()` increments `sink_errors` and capture
continues. `close()` is called on every sink in `finally`, also isolated.

## Sinks

| Sink | Behaviour |
|---|---|
| `NullSink` | Discards events; for benchmarks |
| `CallbackSink` | Calls a function per event; returns an unsubscribe handle via `Engine.subscribe` |
| `JsonlSink` | One compact JSON object per line, flushed per event |
| `QueueSink` | Bounded queue that drops the **oldest** event when full; count reported in health |

Dropping oldest is deliberate: dropping newest would hide a burst that is
already late. Every drop touches `Counters.dropped_events`, so there is no
silent loss.

## Health

`HealthSnapshot` reports backend, state, source, packets, bytes, decoder
errors, dropped events, sink errors, kernel drops (P1 placeholders, always 0 in
P0), duration, pps, and an optional error string. It never raises and is cheap
enough to poll.

## What is deliberately absent

No `/filter` (service detection), no `/mapping` (person/device attribution),
no roster matching, confidence scoring, manual override, BPF filtering, live
capture, proxy, UI, or enforcement path. Those omissions are the subject of
[Why it failed](why-it-failed.md) and [Ethics](ethics.md), not pending work.
