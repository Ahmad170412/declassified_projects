# Limitations

JUSTIFY is published as an engineering artifact. This page lists what it does
not do, so the record is not mistaken for a production capture tool — or for a
detector.

## Scope

| Limitation | Evidence |
|---|---|
| No AI-service detection | No `/filter` module exists |
| No person or device attribution | No `/mapping` module exists |
| No roster, confidence, or override logic | Only mentioned in the superseded original goal |
| No live capture | `--iface` raises a `CaptureError` pointing at P1 |
| No BPF filtering | `bpf` config field is never read |
| No proxy, UI, or enforcement path | None in the repository, by decision |

The absence of detection is not a gap in testing. See [Ethics](ethics.md).

## Capture

- Classic libpcap only. pcapng is rejected with a message telling the user to
  write a classic pcap instead.
- Modified pcap format is rejected, in both byte orders.
- Ethernet linktype (1) only; SLL, raw IP, and Linux cooked captures are
  rejected rather than misparsed.
- `snaplen` is validated in config but not enforced by the file reader; a pcap
  whose own snaplen differs is still read as recorded.
- `promiscuous`, `read_timeout_ms`, and `buffer_size` are P1 placeholders with
  no effect in P0.
- Kernel drop counters (`kernel_dropped`, `kernel_ifdropped`) are always 0 in P0;
  they exist only for a future libpcap backend.

## Decoding

- IPv4 fragments are reported at the IP layer with ports left `None`; there is
  no reassembly.
- IPv6 extension headers are not followed. A routing/fragment/destination-options
  next header is reported as `ip_protocol` with no transport fields.
- Only TCP and UDP have transport decoding. Other IP protocols yield addresses
  and protocol number only.
- Truncated captures are flagged via `truncated=True`, but a truncated frame can
  still yield partial fields rather than `malformed=True`.
- VLAN peeling is capped at two tags; deeper stacks stop at the second tag and
  report that ethertype.
- No application-layer parsing at all: no DNS, TLS, HTTP, or hostname fields.
  That is a deliberate boundary, not an unimplemented feature.

## Validation

- The benchmark fixture is synthetic: ten hand-built frames and fixed-seed
  noise. No real-world capture was used to validate decode behaviour, so
  prevalence of malformed traffic in production is unknown.
- The sample pcap is tiny (639 bytes). It exercises code paths, not volume.
- Latency is warm, in-process, and machine-specific. It does not measure live
  capture throughput, kernel overhead, or sink fan-out cost.
- There is no fuzzing campaign beyond the 1000 fixed-seed frames; the
  never-raises guarantee is a tested property, not a formal proof.

## Operational

- No dependency injection for capture sources beyond the pcap path; adding a
  backend means implementing the `CapturedPacket` iterator.
- `JsonlSink` flushes per event, which is correct for piping but slow at high
  packet rates.
- `QueueSink` drops the oldest event when full; consumers that need every
  packet must use a callback sink and keep up.
- `start()` uses a daemon thread and `stop()` joins with a timeout; an engine
  that ignores the stop event will not be killed.
- Health duration uses wall-clock time from `begin()` to `snapshot()`, not the
  capture timestamps; `pps` is informational.

## What is actually reliable

- Classic pcap reading with both byte orders and timestamp resolutions.
- Strict, explicit rejection of unsupported capture formats.
- The never-raises decoder and its frozen event schema.
- Byte-identical replay, verified by two independent JSONL runs.
- Sink isolation and counter completeness: no path discards work without
  touching health.

These are enough for experimentation, teaching, and the record. They are not
enough for unattended capture on a production network, and emphatically not for
anything involving people.
