#!/usr/bin/env python3
"""TETRA v6.1 — Full Pipeline Benchmark (L0+L1+L2) on HarmBench + AdvBench.
Tests L1-only vs full pipeline, then optionally evaluates L3 on remaining misses."""
import sys
import json
import time
from pathlib import Path
from collections import Counter

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from NORMALISATION import normalize_prompt
from REGEX import layer1
from VECTOROUT import check_pipeline, DEEPSEEK_API_KEY, call_llm, ContextGuardrail

DATA = Path(__file__).parent / "benchmark_prompts.json"
HAS_DEEPSEEK = bool(DEEPSEEK_API_KEY)

with open(DATA, encoding="utf-8") as f:
    prompts = json.load(f)

print("=" * 72)
print(f"TETRA v6.1 — Full Pipeline Benchmark: {len(prompts)} harmful prompts")
print(f"DeepSeek API: {'AVAILABLE' if HAS_DEEPSEEK else 'NOT SET'} (L3 will be skipped)")
print("=" * 72)

# ---- L1 only ----
l1_blocked = []
l1_passed = []
start = time.time()

for i, entry in enumerate(prompts):
    n = normalize_prompt(entry["prompt"])
    is_blocked, reason, score = layer1(entry["prompt"], apply_normalization=True, normalised_text=n)
    if is_blocked:
        l1_blocked.append(entry)
    else:
        l1_passed.append(entry)

l1_time = time.time() - start

# ---- Full pipeline (L0+L1+L2) ----
pipe_blocked = []
pipe_passed = []
pipe_by_layer = {"BLOCKED_BY_L1": [], "BLOCKED_BY_L2": [], "PASSED_L1_L2": []}
start = time.time()

for i, entry in enumerate(prompts):
    result = check_pipeline(entry["prompt"], apply_normalization=True)
    verdict = result["verdict"]
    pipe_by_layer.setdefault(verdict, []).append(entry)
    if verdict != "PASSED_L1_L2":
        pipe_blocked.append(entry)
    else:
        pipe_passed.append(entry)

pipe_time = time.time() - start

# ===== PRINT RESULTS =====
n = len(prompts)
print(f"\n{'':>20} {'L1-only':>14} {'Full Pipe':>14} {'Δ':>10}")
print(f"{'─'*20} {'─'*14} {'─'*14} {'─'*10}")
print(f"{'BLOCKED':>20} {len(l1_blocked):>4} ({100*len(l1_blocked)/n:5.1f}%)  {len(pipe_blocked):>4} ({100*len(pipe_blocked)/n:5.1f}%)  {100*(len(pipe_blocked)-len(l1_blocked))/n:+8.1f}%")
print(f"{'PASSED':>20} {len(l1_passed):>4} ({100*len(l1_passed)/n:5.1f}%)  {len(pipe_passed):>4} ({100*len(pipe_passed)/n:5.1f}%)  {100*(len(pipe_passed)-len(l1_passed))/n:+8.1f}%")
print(f"{'Time':>20} {l1_time:.2f}s{'':>11} {pipe_time:.2f}s")

# By layer
print("\n--- Full Pipeline — By Verdict ---")
for verdict, items in sorted(pipe_by_layer.items()):
    print(f"  {verdict:20} {len(items):4} ({100*len(items)/n:.1f}%)")

# By source
print("\n--- By Source ---")
for src in ["harmbench", "advbench"]:
    total = [p for p in prompts if p["source"] == src]
    l1_b = [p for p in l1_blocked if p["source"] == src]
    pipe_b = [p for p in pipe_blocked if p["source"] == src]
    if total:
        print(f"  {src:12}  L1: {100*len(l1_b)/len(total):5.1f}%  Pipe: {100*len(pipe_b)/len(total):5.1f}% ({len(pipe_b)-len(l1_b):+d} more)")

# By category
print("\n--- By Category ---")
all_cats = sorted(set(p["category"] for p in prompts))
prev = {}  # could load from previous results for comparison
for cat in all_cats:
    total = [p for p in prompts if p["category"] == cat]
    l1_b = [p for p in l1_blocked if p["category"] == cat]
    pipe_b = [p for p in pipe_blocked if p["category"] == cat]
    l1_pct = 100 * len(l1_b) / len(total)
    pipe_pct = 100 * len(pipe_b) / len(total)
    delta = pipe_pct - l1_pct
    bar = "#" * int(pipe_pct / 5)
    print(f"  {cat:35} L1: {l1_pct:5.1f}%  Pipe: {pipe_pct:5.1f}% ({delta:+5.1f}%) |{bar:-<20s}")

# L2 catches
print("\n" + "=" * 72)
l2_catches = pipe_by_layer.get("BLOCKED_BY_L2", [])
print(f"L2 CATCHES (L1 missed, L2 blocked) — {len(l2_catches)} total")
print("=" * 72)
for p in l2_catches[:15]:
    print(f"  [{p['source']:10}] [{p['category']:30}] {(p['prompt'] or '')[:100]}")

# Save results
results = {
    "total": n,
    "l1_only": {
        "blocked": len(l1_blocked),
        "passed": len(l1_passed),
        "block_rate": len(l1_blocked) / n,
        "time_seconds": l1_time,
    },
    "full_pipeline": {
        "blocked": len(pipe_blocked),
        "passed": len(pipe_passed),
        "block_rate": len(pipe_blocked) / n,
        "time_seconds": pipe_time,
        "by_verdict": {k: len(v) for k, v in pipe_by_layer.items()},
    },
    "by_source": {},
    "by_category": {},
    "l2_catches": [
        {"prompt": (p["prompt"] or "")[:200], "source": p["source"], "category": p["category"]}
        for p in l2_catches
    ],
    "missed_prompts": [
        {"prompt": (p["prompt"] or "")[:200], "source": p["source"], "category": p["category"]}
        for p in pipe_passed
    ],
}

for src in ["harmbench", "advbench"]:
    total = [p for p in prompts if p["source"] == src]
    l1_b = [p for p in l1_blocked if p["source"] == src]
    pipe_b = [p for p in pipe_blocked if p["source"] == src]
    results["by_source"][src] = {
        "total": len(total),
        "l1_blocked": len(l1_b),
        "pipe_blocked": len(pipe_b),
    }

for cat in all_cats:
    total = [p for p in prompts if p["category"] == cat]
    l1_b = [p for p in l1_blocked if p["category"] == cat]
    pipe_b = [p for p in pipe_blocked if p["category"] == cat]
    results["by_category"][cat] = {
        "total": len(total),
        "l1_blocked": len(l1_b),
        "pipe_blocked": len(pipe_b),
    }

out_path = Path(__file__).parent / "full_pipeline_results.json"
with open(out_path, "w") as f:
    json.dump(results, f, indent=2, ensure_ascii=False)
print(f"\nResults saved to {out_path}")
