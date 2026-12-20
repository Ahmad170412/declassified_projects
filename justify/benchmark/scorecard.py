"""The one authoritative JUSTIFY scorecard.

Run from the ``justify/`` folder::

    python benchmark/scorecard.py

It writes ``benchmark/scorecard_results.json`` and nothing else to the repo
(intermediate JSONL files live in a temporary directory). No other result set
is published; see ``docs/results.md`` and ``docs/philosophy.md``.
"""

from __future__ import annotations

import hashlib
import json
import platform
import statistics
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from benchmark.make_fixtures import build_frames, random_frames, write_sample  # noqa: E402
from engine import CaptureConfig, Engine  # noqa: E402
from engine.decode import decode  # noqa: E402
from engine.sinks import JsonlSink  # noqa: E402


def _digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> int:
    frames = build_frames()
    data_dir = ROOT / "data"
    data_dir.mkdir(exist_ok=True)
    sample = write_sample(data_dir / "sample.pcap")

    # 1. End-to-end replay: correct count, ordered indices, health counters.
    events: list[object] = []
    engine = Engine(CaptureConfig(pcap_path=sample))
    engine.subscribe(events.append)
    processed = engine.run()
    health = engine.health()

    # 2. Determinism: two independent JSONL replays must be byte-identical.
    with tempfile.TemporaryDirectory() as tmp:
        digests = []
        for name in ("a.jsonl", "b.jsonl"):
            out = Path(tmp) / name
            Engine(CaptureConfig(pcap_path=sample), JsonlSink(out)).run()
            digests.append(_digest(out))
    byte_identical = digests[0] == digests[1]

    # 3. Never-raises property under fixed-seed noise.
    noise = random_frames(1000)
    exceptions = 0
    malformed = 0
    for index, blob in enumerate(noise):
        try:
            event = decode(
                blob,
                ts=float(index),
                clock=0.0,
                index=index,
                caplen=len(blob),
                original_len=len(blob),
            )
        except Exception:
            exceptions += 1
        else:
            malformed += int(event.malformed)

    # 4. Decode latency: 50 warm passes over the fixture, no I/O in the loop.
    latencies: list[float] = []
    for _ in range(50):
        for index, (_ts, frame) in enumerate(frames):
            started = time.perf_counter()
            decode(
                frame,
                ts=float(index),
                clock=0.0,
                index=index,
                caplen=len(frame),
                original_len=len(frame),
            )
            latencies.append((time.perf_counter() - started) * 1000.0)
    ordered = sorted(latencies)

    def percentile(p: float) -> float:
        return ordered[min(int(len(ordered) * p), len(ordered) - 1)]

    results = {
        "generated_by": "python benchmark/scorecard.py",
        "environment": {
            "python": platform.python_version(),
            "platform": platform.platform(),
        },
        "replay": {
            "packets_in_fixture": len(frames),
            "packets_processed": processed,
            "events_emitted": len(events),
            "indices_ordered": [e.index for e in events] == list(range(len(frames))),
            "malformed_frames": health.decoder_errors,
            "sanity": "exactly one decode per packet; sink isolation counted separately",
        },
        "determinism": {
            "byte_identical": byte_identical,
            "sha256_jsonl": digests[0],
        },
        "never_raises": {
            "random_frames": len(noise),
            "exceptions": exceptions,
            "flagged_malformed": malformed,
            "seed": 0,
        },
        "latency_ms": {
            "samples": len(latencies),
            "p50": round(percentile(0.50), 3),
            "p95": round(percentile(0.95), 3),
            "mean": round(statistics.fmean(latencies), 3),
            "note": "warm in-process decode; excludes capture I/O, model loads and sinks",
        },
        "original_goal": {
            "detection_or_attribution_implemented": False,
            "built": ["capture", "decode", "sinks", "health", "cli"],
            "unbuilt": [
                "live capture (P1)",
                "BPF filtering (P1)",
                "/filter AI-service detection",
                "/mapping person or device attribution",
                "roster matching, confidence scoring, manual override",
                "Flask process and UI",
            ],
        },
    }

    target = ROOT / "benchmark" / "scorecard_results.json"
    target.write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")

    r = results
    print(f"packets: {r['replay']['packets_processed']}/{r['replay']['packets_in_fixture']}")
    print(f"deterministic: {r['determinism']['byte_identical']}")
    print(f"never-raises: {r['never_raises']['exceptions']} exceptions / {r['never_raises']['random_frames']} frames")
    print(f"latency p50/p95: {r['latency_ms']['p50']} / {r['latency_ms']['p95']} ms")
    print(f"wrote {target.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
