<div align="center">
  <img src="assets/logo.svg" alt="JUSTIFY — passive capture engine" width="240"/>
  <h1>JUSTIFY</h1>
  <p>
    <strong>A passive packet-capture engine — and the record of a goal that was not achieved.</strong><br/>
    Deterministic pcap replay, hand-rolled L2/L3/L4 decoding, frozen event objects.<br/>
    No detection, no attribution, no surveillance.
  </p>
  <p>
    <img alt="Python 3.11+" src="https://img.shields.io/badge/python-3.11%2B-3776AB?logo=python&logoColor=white">
    <img alt="MIT License" src="https://img.shields.io/badge/license-MIT-22c55e">
    <img alt="Research artifact" src="https://img.shields.io/badge/status-research%20artifact-6366f1">
    <img alt="Zero runtime dependencies" src="https://img.shields.io/badge/dependencies-none-06b6d4">
  </p>
  <p>
    <a href="docs/README.md">Docs</a> ·
    <a href="docs/architecture.md">Architecture</a> ·
    <a href="docs/results.md">Results</a> ·
    <a href="docs/ethics.md">Ethics</a> ·
    <a href="docs/why-it-failed.md">Why it failed</a>
  </p>
</div>

> **Status: engineering artifact, not a product.** JUSTIFY's original purpose was
> to help identify who was likely using an AI service in a supervised room. That
> purpose was **never implemented** and is not revived here. What shipped is the
> ethically neutral part: a passive capture engine that turns packets into
> immutable, replayable events. The failed ambition, its technical limits, and
> the ethical reasons for stopping are documented rather than hidden.

## Why JUSTIFY?

- **The neutral layer is worth keeping.** Capturing and decoding network frames
  correctly, deterministically, and without dependencies is real engineering. It
  is also usable for legitimate work: network debugging, traffic accounting,
  teaching, and reproducibility research.
- **The ambitious layer was a mistake.** Detecting "AI service use" and
  attributing it to a person is unreliable under ordinary network conditions and
  crosses into monitoring people. The engine deliberately knows nothing about
  services, people, hostnames-to-identities, or enforcement.
- **Measured honestly.** One result set, one command, no detection numbers that
  do not exist. The headline results are paired with the negative result in the
  same table.
- **A useful negative result.** The decision ladder, the impossibility notes,
  and the ethical analysis are the point of the publication.

## Results at a glance

| Dimension | Result |
|---|---|
| Replay of committed fixture | **10/10** packets, ordered, one event each |
| Determinism | **byte-identical** JSONL across two independent replays |
| Decode never raises | **0 / 1000** fixed-seed noise frames caused an exception |
| Malformed frames correctly flagged | **562** of the noise frames |
| Decode latency (warm, in-process) | **p50 0.009 ms / p95 0.009 ms** |
| Original goal delivered | **0% — no detection or attribution layer was built** |

Read [Results](docs/results.md) before quoting any number. The last row is not a
footnote: it is the reason this project is in an archive.

## Architecture

```
pcap file ──► PcapFileReader ──► decode() ──► PacketEvent ──► sinks
                 (P0 source)    (L2/L3/L4)    (frozen)      (JSONL / queue / callback)
                                   │
                                   └──► Counters ──► HealthSnapshot
```

| Stage | Module | Role |
|---|---|---|
| Capture | `engine/capture.py` | Classic pcap reader; both byte orders, µs/ns timestamps |
| Decode | `engine/decode.py` | Ethernet (+ VLAN/QinQ), IPv4, IPv6, TCP/UDP; never raises |
| Events | `engine/types.py` | Frozen, serialisable `PacketEvent` / `HealthSnapshot` |
| Pipeline | `engine/pipeline.py` | One blocking loop; sink isolation; lifecycle states |
| Sinks | `engine/sinks.py` | JSONL, bounded queue (drop-oldest), callback, null |
| Health | `engine/health.py` | Every dropped or failed event is counted |

Full ladders: [Architecture](docs/architecture.md).

## Quick start

```bash
python -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt

# Replay the committed fixture as JSONL
python -m engine --pcap data/sample.pcap --limit 5

# Reproduce the one authoritative result set
python benchmark/scorecard.py

# Run the suite (32 tests)
python -m pytest -q
```

## Features

| Feature | Description |
|---|---|
| Pure decode | No runtime dependencies; fields read directly from the buffer |
| Historical timestamps | `ts` comes from the capture record, never the host clock |
| Deterministic replay | Same pcap → same bytes, every time |
| Malformed tolerance | Bad input becomes `malformed=True`, never a traceback |
| Sink isolation | A raising sink is counted in health, capture continues |
| Bounded fan-out | Drop-oldest queue keeps consumers looking at current traffic |
| Health counters | Packets, bytes, decoder errors, drops, sink errors, duration, pps |

## Repository structure

```
.
├── README.md
├── LICENSE                 # MIT, code only
├── requirements.txt        # pytest only
├── engine/                 # the capture engine (P0)
├── tests/                  # 32 tests, hand-built frames + scorecard guards
├── benchmark/              # the one scorecard + held-out set
├── data/sample.pcap        # committed, regenerable fixture
├── docs/                   # 12 focused documentation pages
├── release_assets/         # staging placeholder, not committed
└── assets/logo.svg
```

## Documentation

| Page | Contents |
|---|---|
| [Documentation index](docs/README.md) | Map and snapshot history |
| [Philosophy](docs/philosophy.md) | Principles and tradeoffs |
| [Architecture](docs/architecture.md) | Module map and decode ladders |
| [Configuration](docs/configuration.md) | Env vars, CLI flags, P1 placeholders |
| [Usage](docs/usage.md) | CLI, Python API, sinks, health |
| [Benchmarks](docs/benchmarks.md) | Suites, reproduction, what is not measured |
| [Results](docs/results.md) | The authoritative scorecard |
| [Data and provenance](docs/data-and-provenance.md) | Fixtures and licensing |
| [Limitations](docs/limitations.md) | What was not achieved |
| [Why it failed](docs/why-it-failed.md) | Technical, structural, and ethical causes |
| [Ethics](docs/ethics.md) | Why the original goal was not pursued |
| [Original goal](docs/original-goal.md) | Superseded intent, kept for provenance |

## License

Code is **MIT**. The fixtures are hand-built and carry no third-party dataset
terms. The original goal document is retained as historical context only; it is
not a specification for shipped behaviour.
