# Configuration

Configuration is deliberately plain: a dataclass plus a few environment
variables. No config files, no schema library, and no hidden defaults beyond
the dataclass fields.

> **Historical note:** the env vars exist so "the eventual Flask process" could
> pass capture settings through. That process was never built. The variables are
> kept for provenance and for the CLI, not because a server consumes them.

## Environment variables

| Variable | Maps to | Purpose |
|---|---|---|
| `ENGINE_PCAP` | `pcap_path` | Path to a classic pcap file to replay |
| `ENGINE_IFACE` | `iface` | Interface name; only produces the P1 "not implemented" error |
| `ENGINE_BPF` | `bpf` | BPF expression; P1 placeholder, never read |

`CaptureConfig.from_env(**overrides)` reads these, then applies any non-`None`
overrides passed by the CLI. CLI arguments therefore win over env vars.

## `CaptureConfig` fields

| Field | Default | Status |
|---|---|---|
| `pcap_path` | `None` | P0 source; validated as the capture source |
| `iface` | `None` | P1 only; `run()` rejects it with a clear error |
| `bpf` | `None` | P1 placeholder; stored, never applied |
| `snaplen` | `65535` | Validated (> 0) but not enforced by the file reader |
| `promiscuous` | `True` | P1 placeholder; no effect |
| `read_timeout_ms` | `100` | P1 placeholder; no effect |
| `buffer_size` | `8 MiB` | P1 placeholder; no effect |
| `queue_max` | `8192` | Bound for `Engine.attach_queue()` |
| `limit` | `None` | Stop after N packets; used by tests and demos |

`validate()` raises `ValueError` when neither `pcap_path` nor `iface` is set,
when `snaplen <= 0`, or when `queue_max <= 0`. It is called in `Engine.__init__`,
so an invalid config fails before any sink is opened.

## CLI flags

| Flag | Purpose |
|---|---|
| `--pcap FILE` | Replay a classic pcap file |
| `--iface NAME` | P1 placeholder; produces a clear error |
| `--bpf FILTER` | P1 placeholder; accepted, unused |
| `--jsonl PATH` | Write events here; `-` means stdout (default) |
| `--limit N` | Stop after N packets |
| `--quiet` | Decode but discard events, for benchmarks |
| `--stats` | Print counters to stderr at exit |
| `--version` | Print engine version |

## Detection thresholds

There are none. JUSTIFY has no score threshold, block threshold, anchor
similarity, or roster file, because it has no detector and no attribution layer.
Configuration that would control those belongs to a project that was not built;
see [Why it failed](why-it-failed.md) and [Ethics](ethics.md).
