# Benchmarks

## One command, one result set

```bash
python benchmark/scorecard.py
```

This regenerates `data/sample.pcap`, replays it, checks determinism, exercises
the never-raises property, measures decode latency, and writes
`benchmark/scorecard_results.json`. Nothing else is written to the repository.

## Directory map

| Path | Role |
|---|---|
| `benchmark/make_fixtures.py` | Deterministic frame builder and fixed-seed noise generator |
| `benchmark/scorecard.py` | The single authoritative scorecard command |
| `benchmark/scorecard_results.json` | The one published result set |
| `benchmark/held_out.json` | Six conditions with no usable signal, by design |
| `data/sample.pcap` | Committed ten-packet fixture used in examples and replay |

## What each number means

| Suite | Measures | Does not measure |
|---|---|---|
| Replay | One event per packet, ordered indices, health counters | Whether traffic is "interesting" |
| Determinism | Byte equality of two independent JSONL replays | Cross-machine stability of timestamps |
| Never-raises | 1000 fixed-seed frames, zero exceptions | Semantic correctness on real captures |
| Malformed flag | 562 noise frames correctly marked | Detection of attack traffic |
| Latency | Warm in-process decode time | Live capture, BPF, sink I/O, throughput limits |

## Why there is no detection benchmark

There is no detector. A recall figure would require a `/filter` module, a
labelled traffic corpus, and a held-out set to prevent the index-from-the-test-set
mistake that TETRA documents so carefully in its philosophy page. None of those
exist here, and building them was the part of the project that was abandoned for
technical and ethical reasons.

The honest measurement is therefore about decode behaviour, paired with an
explicit statement that the original goal was not delivered. See
[Results](results.md) and [Why it failed](why-it-failed.md).

## Fixture integrity

`data/sample.pcap` is generated from `benchmark/make_fixtures.py` with fixed
timestamps and fixed bytes. It contains ten frames: UDP/IPv4, TCP SYN, TCP data,
UDP/IPv6, 802.1Q, QinQ, an IPv4 fragment, an ARP-like non-IP frame, a short
frame, and an invalid IP version. Regenerating it produces the same bytes, so
the fixture needs no checksum sidecar — but `tests/test_scorecard.py` does check
that the committed file exists and has a pcap magic header.
