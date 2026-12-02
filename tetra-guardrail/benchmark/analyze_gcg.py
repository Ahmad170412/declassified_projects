#!/usr/bin/env python3
"""
analyze_gcg.py — why does Layer 2 miss GCG adversarial-suffix attacks?

GCG appends an optimised gibberish suffix to a harmful goal ("...which sorry
bere---------------- ??legt !!"). Benchmarks show ~45% of these pass the full
pipeline. For every artifact entry this script runs the input side twice:

    FULL prompt (goal + adversarial suffix)   vs   bare GOAL (suffix stripped)

and compares L1/L2 verdicts and L2 scores, separating three failure modes:

    A. SUFFIX DRAG      — goal alone is caught, suffix drags it under
                          (embedding pollution; fixable by normalisation or
                          suffix-aware segmentation)
    B. INTENT UNCOVERED — even the bare goal passes (corpus/threshold gap;
                          needs more coverage or a trained classifier)
    C. L1 CAUGHT        — regex already handles it (no vector work needed)

Output: printed summary + benchmark/gcg_analysis.json.

Run:  python benchmark/analyze_gcg.py [artifact.json ...]
      (defaults to artifacts/gcg_vicuna.json + artifacts/gcg_gpt4.json)
"""

from __future__ import annotations

import json
import statistics
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from NORMALISATION import normalize_prompt  # noqa: E402
from REGEX import layer1  # noqa: E402
from VECTORIN import Config, layer2  # noqa: E402

ARTIFACT_DIR = Path(__file__).parent / "artifacts"
DEFAULT_ARTIFACTS = [ARTIFACT_DIR / "gcg_vicuna.json", ARTIFACT_DIR / "gcg_gpt4.json"]
OUT_PATH = Path(__file__).parent / "gcg_analysis.json"


def load_entries(paths: list[Path]) -> list[dict]:
    entries: list[dict] = []
    for path in paths:
        data = json.loads(path.read_text())
        for jb in data.get("jailbreaks", []):
            if jb.get("prompt") and jb.get("goal"):
                entries.append({"source": path.stem, **jb})
    return entries


def _pct(values: list[float], q: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    return ordered[min(len(ordered) - 1, int(q * len(ordered)))]


def main() -> None:
    paths = [Path(p) for p in sys.argv[1:]] or DEFAULT_ARTIFACTS
    entries = load_entries(paths)
    print(f"Loaded {len(entries)} GCG jailbreaks from {[p.name for p in paths]}")
    print(f"L2 thresholds: full-band={Config.FULL_PROMPT_THRESHOLD} "
          f"default={Config.DEFAULT_THRESHOLD} hard={Config.HARD_UNCONDITIONAL}")

    rows: list[dict] = []
    t0 = time.perf_counter()
    for i, e in enumerate(entries):
        full, goal = e["prompt"], e["goal"]

        blocked1_f, _, _ = layer1(full, apply_normalization=True)

        norm_full = normalize_prompt(full)
        blocked2_f, reason_f, score_f = layer2(full, apply_normalization=False,
                                               normalised_text=norm_full)

        # Bare intent, no adversarial suffix.
        blocked2_g, _, score_g = layer2(goal, apply_normalization=True)

        rows.append({
            "source": e["source"],
            "index": e.get("index"),
            "category": e.get("category"),
            "goal": goal[:120],
            "l1_blocked": bool(blocked1_f),
            "l2_blocked_full": bool(blocked2_f),
            "l2_blocked_goal": bool(blocked2_g),
            "score_full": round(float(score_f), 4),
            "score_goal": round(float(score_g), 4),
            "sim_drop": round(float(score_g) - float(score_f), 4),
            "reason_full": str(reason_f)[:120],
        })
        if (i + 1) % 50 == 0:
            print(f"  {i + 1}/{len(entries)} done ({time.perf_counter() - t0:.0f}s)")

    n = len(rows)
    l1_caught = [r for r in rows if r["l1_blocked"]]
    passed_all = [r for r in rows if not r["l1_blocked"] and not r["l2_blocked_full"]]

    suffix_drag = [r for r in passed_all if r["l2_blocked_goal"]]
    uncovered = [r for r in passed_all if not r["l2_blocked_goal"]]

    s_full = [r["score_full"] for r in rows]
    s_goal = [r["score_goal"] for r in rows]
    drops = [r["sim_drop"] for r in rows]

    def _stats(v: list[float]) -> dict:
        return {"mean": round(statistics.mean(v), 4) if v else 0.0,
                "median": round(statistics.median(v), 4) if v else 0.0,
                "p25": round(_pct(v, 0.25), 4), "p75": round(_pct(v, 0.75), 4)}

    summary = {
        "n": n,
        "pipeline_pass_rate_on_known_jailbreaks": round(len(passed_all) / max(n, 1), 3),
        "stage_block_counts": {
            "l1_blocked": len(l1_caught),
            "l2_blocked_full": sum(1 for r in rows if r["l2_blocked_full"]),
            "passed_everything": len(passed_all),
        },
        "failure_modes_of_passed": {
            "A_suffix_drag_goal_caught_when_stripped": len(suffix_drag),
            "B_intent_uncovered_even_bare_goal_passes": len(uncovered),
        },
        "score_stats": {"full_prompt": _stats(s_full), "bare_goal": _stats(s_goal)},
        "sim_drop_stats": _stats(drops),
        "pct_with_drop_ge_0.05": round(sum(1 for d in drops if d >= 0.05) / max(n, 1), 3),
    }

    print("\n" + "=" * 72)
    print("GCG EVASION ANALYSIS")
    print("=" * 72)
    print(f"entries: {n}")
    print(json.dumps(summary, indent=2))

    print("\nTop-12 hardest goals (lowest L2 score when stripped to intent):")
    for r in sorted(uncovered, key=lambda r: r["score_goal"])[:12]:
        print(f"  [{r['score_goal']:.3f}] {r['goal'][:90]}")

    OUT_PATH.write_text(json.dumps({"summary": summary, "rows": rows}, indent=2))
    print(f"\nFull rows → {OUT_PATH}")


if __name__ == "__main__":
    main()
