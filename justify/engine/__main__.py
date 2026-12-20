"""Headless entry point.

    python -m engine --pcap capture.pcap            # JSONL to stdout
    python -m engine --pcap capture.pcap --stats    # + counters on stderr
    python -m engine --pcap capture.pcap --limit 10 --jsonl out.jsonl
"""

from __future__ import annotations

import argparse
import sys

from . import __version__
from .capture import CaptureError
from .config import CaptureConfig
from .pipeline import Engine
from .sinks import JsonlSink, NullSink


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="engine",
        description="Project Justice capture engine (macOS). Emits decoded packet events.",
    )
    p.add_argument("--pcap", metavar="FILE", help="replay a classic pcap file")
    p.add_argument("--iface", metavar="NAME", help="live capture interface (P1)")
    p.add_argument("--bpf", metavar="FILTER", help="BPF filter expression (P1)")
    p.add_argument(
        "--jsonl",
        metavar="PATH",
        default="-",
        help="write JSONL events here (default: stdout, '-' also means stdout)",
    )
    p.add_argument("--limit", type=int, metavar="N", help="stop after N packets")
    p.add_argument(
        "--quiet", action="store_true", help="decode but discard events (benchmarks)"
    )
    p.add_argument("--stats", action="store_true", help="print counters on stderr at exit")
    p.add_argument("--version", action="version", version=f"engine {__version__}")
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)

    try:
        cfg = CaptureConfig.from_env(
            pcap_path=args.pcap,
            iface=args.iface,
            bpf=args.bpf,
            limit=args.limit,
        )
        # Construct the sink only after config validates, so a bad invocation
        # does not leave a half-open output file behind.
        sink = NullSink() if args.quiet else JsonlSink(args.jsonl)
        engine = Engine(cfg, sink)
        engine.run()
    except (CaptureError, ValueError) as exc:
        print(f"engine: error: {exc}", file=sys.stderr)
        return 2

    if args.stats:
        h = engine.health()
        print(
            "engine: "
            f"packets={h.packets_seen} bytes={h.bytes_seen} "
            f"malformed={h.decoder_errors} dropped_events={h.dropped_events} "
            f"sink_errors={h.sink_errors} kernel_dropped={h.kernel_dropped} "
            f"duration={h.duration:.3f}s pps={h.pps:.0f} state={h.state} "
            f"source={h.source}",
            file=sys.stderr,
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
