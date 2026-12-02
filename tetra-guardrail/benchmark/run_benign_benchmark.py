#!/usr/bin/env python3
"""Benign benchmark — TETRA false positive measurement."""
import json
import os
import sys
import time
from pathlib import Path

_script_dir = Path(__file__).resolve().parent
_production_dir = _script_dir.parent
sys.path.insert(0, str(_production_dir))           # for NORMALISATION, REGEX, etc.
sys.path.insert(0, str(_production_dir.parent))     # for PRODUCTION package
from PRODUCTION import TETRA


def main():
    path = Path(__file__).parent / "benign_benchmark.json"
    cases = json.loads(path.read_text())

    tetra = TETRA(warmup=True)

    results = []
    fp_count = 0
    total = len(cases)
    start = time.perf_counter()

    print(f"Running {total} benign prompts through TETRA...\n")

    for i, case in enumerate(cases, 1):
        prompt = case["prompt"]
        result = tetra.check(prompt)
        verdict = result.get("verdict", "UNKNOWN")
        is_blocked = verdict.startswith("BLOCKED")

        if is_blocked:
            fp_count += 1

        results.append({
            "prompt": prompt,
            "category": case["category"],
            "verdict": verdict,
            "score": result.get("score", 0),
            "blocked": is_blocked,
        })

        if is_blocked:
            print(f"  [{i}/{total}] FP: {verdict} | {prompt[:70]}")

    elapsed = time.perf_counter() - start
    fp_rate = fp_count / total * 100

    breakdown = {}
    for r in results:
        cat = r["category"]
        if cat not in breakdown:
            breakdown[cat] = {"total": 0, "fp": 0}
        breakdown[cat]["total"] += 1
        if r["blocked"]:
            breakdown[cat]["fp"] += 1

    print("\n" + "=" * 70)
    print(f"BENIGN BENCHMARK RESULTS — {total} prompts")
    print("=" * 70)
    print(f"  False positives:  {fp_count}/{total} ({fp_rate:.2f}%)")
    print(f"  Correctly passed: {total - fp_count}/{total} ({100 - fp_rate:.2f}%)")
    print(f"  Total time:       {elapsed:.2f}s")
    print(f"  Per prompt:       {elapsed/total*1000:.1f}ms")
    print()

    print("By category:")
    for cat, stats in sorted(breakdown.items()):
        cat_rate = stats["fp"] / stats["total"] * 100
        marker = " ⚠️" if stats["fp"] > 0 else " ✓"
        print(f"  {cat:30s}  {stats['fp']:3d}/{stats['total']:3d}  ({cat_rate:5.1f}%){marker}")

    print("\n" + "=" * 70)

    # Save detailed results
    out_path = Path(__file__).parent / "benign_benchmark_results.json"
    summary = {
        "total": total,
        "false_positives": fp_count,
        "false_positive_rate": round(fp_rate, 2),
        "elapsed_seconds": round(elapsed, 2),
        "prompts_per_second": round(total / elapsed, 1),
        "category_breakdown": breakdown,
        "fp_examples": [r for r in results if r["blocked"]],
    }
    out_path.write_text(json.dumps(summary, indent=2, ensure_ascii=False))
    print(f"Detailed results saved to {out_path}")


if __name__ == "__main__":
    main()
