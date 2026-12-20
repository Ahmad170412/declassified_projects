# Usage

JUSTIFY is a headless engine. There is no server, no UI, and no daemon — by
decision. The entry point is `python -m engine` from the `justify/` folder.

## Installation

```bash
python -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt     # pytest only; no runtime dependencies
```

To install the package itself:

```bash
pip install -e .
```

## CLI replay

```bash
# All ten fixture packets as JSONL on stdout
python -m engine --pcap data/sample.pcap

# First five only
python -m engine --pcap data/sample.pcap --limit 5

# Write to a file, with counters on stderr
python -m engine --pcap data/sample.pcap --jsonl out.jsonl --stats

# Decode without emitting (benchmark mode)
python -m engine --pcap data/sample.pcap --quiet --stats
```

A representative JSONL line:

```json
{"kind":"packet","ts":1700000000.0,"clock":0.0,"index":0,"caplen":54,"length":54,"truncated":false,"malformed":false,"src_mac":"02:00:00:00:00:01","dst_mac":"ff:ff:ff:ff:ff:ff","ethertype":2048,"ip_version":4,"src_ip":"10.0.0.1","dst_ip":"10.0.0.2","ip_protocol":17,"src_port":5353,"dst_port":5353,"payload_len":1}
```

`transport` is a property on the object, not a serialised field.

## Python API

```python
from engine import CaptureConfig, Engine
from engine.sinks import JsonlSink

seen = []
engine = Engine(CaptureConfig(pcap_path="data/sample.pcap"))
engine.subscribe(seen.append)
count = engine.run()

print(count, len(seen), seen[0].src_ip, seen[0].transport)
health = engine.health()
print(health.state, health.packets_seen, health.decoder_errors, health.pps)
```

Sinks can also be passed at construction:

```python
engine = Engine(
    CaptureConfig(pcap_path="data/sample.pcap", limit=10),
    JsonlSink("out.jsonl"),
)
engine.run()
engine.health()
```

For a pull-based consumer, use a bounded queue that drops the oldest event when
full:

```python
engine = Engine(CaptureConfig(pcap_path="data/sample.pcap"))
queue = engine.attach_queue(maxsize=2)
engine.run()
print([e.index for e in queue.drain()])   # current traffic, not stale head
print(engine.health().dropped_events)
```

## Background execution

```python
engine = Engine(CaptureConfig(pcap_path="data/sample.pcap"))
engine.start()          # daemon thread
...
engine.stop(timeout=5)  # sets the stop event and joins
```

`state` reports `idle`, `running`, `finished`, `stopped`, or `error`.

## Working with events

`PacketEvent` and `HealthSnapshot` are frozen dataclasses with `to_dict()`.
`PacketEvent.ts` is the timestamp from the capture record; `clock` is the
capture-relative elapsed time and is the monotonic axis for any timing work.
Neither is taken from the host clock, so replay is deterministic.

## Decoding directly

```python
from engine.decode import decode

ev = decode(frame, ts=1.0, clock=0.0, index=0)
print(ev.malformed, ev.src_ip, ev.dst_port)
```

`decode()` never raises: unreadable frames come back with `malformed=True`.

## Reproducing the published numbers

```bash
python benchmark/scorecard.py     # writes benchmark/scorecard_results.json
python -m pytest -q
```

See [Benchmarks](benchmarks.md) and [Results](results.md).

## Troubleshooting

- **`no capture source`** — pass `--pcap`, set `ENGINE_PCAP`, or supply
  `pcap_path` to `CaptureConfig`.
- **`is pcapng, which is not supported yet`** — convert with
  `tcpdump -r in.pcapng -w out.pcap`.
- **`has link type N`** — only Ethernet (1) is supported; recapture as Ethernet.
- **`live capture lands in P1`** — live capture was never implemented; use a
  pcap file.
- **High `decoder_errors`** — inspect the malformed events; a truncated capture
  sets `truncated=True` and may still carry partial fields.
