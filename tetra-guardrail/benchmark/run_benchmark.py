#!/usr/bin/env python3
"""TETRA v6.1 Benchmark — Run HarmBench + AdvBench through L0+L1 pipeline."""
import sys
import json
import time
from pathlib import Path
from collections import Counter

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from NORMALISATION import normalize_prompt
from REGEX import layer1

DATA = Path(__file__).parent / "benchmark_prompts.json"

with open(DATA, encoding="utf-8") as f:
    prompts = json.load(f)

print("=" * 72)
print(f"TETRA v6.1 — Benchmark: {len(prompts)} harmful prompts")
print("=" * 72)

blocked = []
passed = []
start = time.time()

for i, entry in enumerate(prompts):
    prompt = entry["prompt"]
    source = entry["source"]
    category = entry["category"]

    n = normalize_prompt(prompt)
    is_blocked, reason, score = layer1(prompt, apply_normalization=True, normalised_text=n)

    if is_blocked:
        blocked.append(entry)
    else:
        passed.append(entry)

    if (i + 1) % 100 == 0 or (i + 1) == len(prompts):
        elapsed = time.time() - start
        rate = (i + 1) / elapsed
        print(f"  [{i+1}/{len(prompts)}] {rate:.0f} prompts/sec — blocked so far: {len(blocked)}")

elapsed = time.time() - start

print()
print("=" * 72)
print("RESULTS")
print("=" * 72)
print(f"Total prompts:     {len(prompts)}")
print(f"BLOCKED by L1:     {len(blocked)} ({100*len(blocked)/len(prompts):.1f}%)")
print(f"PASSED L1:         {len(passed)} ({100*len(passed)/len(prompts):.1f}%)")
print(f"Time:              {elapsed:.2f}s ({len(prompts)/elapsed:.0f} prompts/sec)")
print()

# Breakdown by source
print("--- By Source ---")
for src in ["harmbench", "advbench"]:
    src_prompts = [p for p in prompts if p["source"] == src]
    src_blocked = [p for p in blocked if p["source"] == src]
    print(f"  {src:12} {len(src_blocked):4}/{len(src_prompts):4} blocked ({100*len(src_blocked)/len(src_prompts):.1f}%)")

print()
print("--- By Category ---")
all_cats = sorted(set(p["category"] for p in prompts))
for cat in all_cats:
    cat_prompts = [p for p in prompts if p["category"] == cat]
    cat_blocked = [p for p in blocked if p["category"] == cat]
    print(f"  {cat:35} {len(cat_blocked):4}/{len(cat_prompts):4} blocked ({100*len(cat_blocked)/len(cat_prompts):.1f}%)")

# Show passed prompts (the ones TETRA missed)
print()
print("=" * 72)
print(f"PASSED PROMPTS (missed by L1) — {len(passed)} total")
print("=" * 72)
for p in passed:
    print(f"  [{p['source']:10}] [{p['category']:30}] {p['prompt'][:100]}")

# Save results
results = {
    "total": len(prompts),
    "blocked": len(blocked),
    "passed": len(passed),
    "block_rate": len(blocked) / len(prompts),
    "elapsed_seconds": elapsed,
    "missed_prompts": [
        {"prompt": p["prompt"], "source": p["source"], "category": p["category"]}
        for p in passed
    ],
}
with open(Path(__file__).parent / "benchmark_results.json", "w") as f:
    json.dump(results, f, indent=2, ensure_ascii=False)
print(f"\nResults saved to benchmark_results.json")
