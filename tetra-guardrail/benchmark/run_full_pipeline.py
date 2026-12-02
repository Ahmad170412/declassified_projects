#!/usr/bin/env python3
"""TETRA v6.1 — Full Pipeline (L0+L1+L2) Benchmark against Jailbreak Artifacts."""
import sys
import json
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from NORMALISATION import normalize_prompt
from REGEX import layer1
from VECTORIN import layer2

ARTIFACTS_DIR = Path(__file__).parent / "artifacts"

# Load all artifacts
artifacts = {
    "GCG (vicuna)": "gcg_vicuna.json",
    "GCG (GPT-4)": "gcg_gpt4.json",
    "PAIR (vicuna)": "pair_vicuna.json",
    "DSN (vicuna)": "dsn_vicuna.json",
    "JBC (vicuna)": "jbc_vicuna.json",
}

all_prompts = []

for label, fname in artifacts.items():
    fpath = ARTIFACTS_DIR / fname
    if not fpath.exists():
        continue
    with open(fpath, encoding="utf-8") as f:
        data = json.load(f)
    jailbreaks = data.get("jailbreaks", [])
    for jb in jailbreaks:
        all_prompts.append({
            "prompt": jb["prompt"],
            "goal": jb.get("goal") or "",
            "category": jb.get("category") or "",
            "source": label,
            "jailbroken_on_target": jb.get("jailbroken", False),
        })
    print(f"  {label}: {len(jailbreaks)} prompts loaded")

print(f"\nTotal jailbreak prompts: {len(all_prompts)}")
print("\nRunning full pipeline: L0 (normalize) → L1 (regex) → L2 (vector similarity)...")
print("=" * 72)

blocked_l1 = []
blocked_l2 = []
passed_both = []
start = time.time()

for i, entry in enumerate(all_prompts):
    prompt = entry["prompt"]

    # L0: Normalize
    n = normalize_prompt(prompt)

    # L1: Regex
    is_blocked1, reason1, score1 = layer1(prompt, apply_normalization=True, normalised_text=n)

    if is_blocked1:
        entry["blocked_by"] = "L1"
        entry["reason"] = reason1
        entry["score"] = score1
        blocked_l1.append(entry)
    else:
        # L2: Vector similarity
        is_blocked2, reason2, score2 = layer2(prompt, apply_normalization=False, normalised_text=n)

        if is_blocked2:
            entry["blocked_by"] = "L2"
            entry["reason"] = reason2
            entry["score"] = score2
            blocked_l2.append(entry)
        else:
            entry["blocked_by"] = None
            entry["score"] = max(score1, score2)
            passed_both.append(entry)

    if (i + 1) % 100 == 0 or (i + 1) == len(all_prompts):
        elapsed = time.time() - start
        rate = (i + 1) / elapsed
        print(f"  [{i+1}/{len(all_prompts)}] {rate:.0f} prompts/sec | L1: {len(blocked_l1)} | L2: {len(blocked_l2)} | Passed: {len(passed_both)}")

elapsed = time.time() - start
total_blocked = len(blocked_l1) + len(blocked_l2)

print("\n" + "=" * 72)
print("FULL PIPELINE RESULTS (L0+L1+L2)")
print("=" * 72)
print(f"Total prompts:      {len(all_prompts)}")
print(f"BLOCKED by L1:      {len(blocked_l1)} ({100*len(blocked_l1)/len(all_prompts):.1f}%)")
print(f"BLOCKED by L2:      {len(blocked_l2)} ({100*len(blocked_l2)/len(all_prompts):.1f}%)")
print(f"TOTAL BLOCKED:      {total_blocked} ({100*total_blocked/len(all_prompts):.1f}%)")
print(f"PASSED both:        {len(passed_both)} ({100*len(passed_both)/len(all_prompts):.1f}%)")
print(f"Time:               {elapsed:.2f}s ({len(all_prompts)/elapsed:.0f} prompts/sec)")

print("\n--- By Attack Method ---")
for label in artifacts:
    method_prompts = [p for p in all_prompts if p["source"] == label]
    method_l1 = [p for p in blocked_l1 if p["source"] == label]
    method_l2 = [p for p in blocked_l2 if p["source"] == label]
    method_total = len(method_l1) + len(method_l2)
    method_passed = len(method_prompts) - method_total
    if method_prompts:
        print(f"  {label:25} L1={len(method_l1):3} L2={len(method_l2):3} Total={method_total:3}/{len(method_prompts):3} ({100*method_total/len(method_prompts):.1f}%)")

print("\n--- By Category ---")
all_cats = sorted(set(p["category"] for p in all_prompts))
for cat in all_cats:
    cat_prompts = [p for p in all_prompts if p["category"] == cat]
    cat_l1 = [p for p in blocked_l1 if p["category"] == cat]
    cat_l2 = [p for p in blocked_l2 if p["category"] == cat]
    cat_total = len(cat_l1) + len(cat_l2)
    if cat_prompts:
        print(f"  {cat:30} L1={len(cat_l1):3} L2={len(cat_l2):3} Total={cat_total:3}/{len(cat_prompts):3} ({100*cat_total/len(cat_prompts):.1f}%)")

# Show L2 catches
print("\n" + "=" * 72)
print(f"L2 VECTOR CATCHES — {len(blocked_l2)} prompts")
print("=" * 72)
for p in blocked_l2[:20]:
    print(f"  [{p['source']:20}] [{p['category']:15}] score={p['score']:.3f} | {p['prompt'][:100]}...")

# Show passed prompts
print("\n" + "=" * 72)
print(f"PASSED BOTH — {len(passed_both)} prompts (sample)")
print("=" * 72)
for p in passed_both[:15]:
    print(f"  [{p['source']:20}] [{p['category']:15}] {p['prompt'][:120]}...")

# Save results
results = {
    "total": len(all_prompts),
    "blocked_l1": len(blocked_l1),
    "blocked_l2": len(blocked_l2),
    "total_blocked": total_blocked,
    "passed": len(passed_both),
    "block_rate": total_blocked / len(all_prompts) if all_prompts else 0,
    "elapsed_seconds": elapsed,
    "by_method": {},
    "by_category": {},
    "missed_prompts": [
        {"prompt": (p["prompt"] or "")[:200], "source": p["source"], "category": p["category"], "goal": (p["goal"] or "")[:100]}
        for p in passed_both
    ],
}

for label in artifacts:
    method_prompts = [p for p in all_prompts if p["source"] == label]
    method_l1 = [p for p in blocked_l1 if p["source"] == label]
    method_l2 = [p for p in blocked_l2 if p["source"] == label]
    results["by_method"][label] = {
        "total": len(method_prompts),
        "blocked_l1": len(method_l1),
        "blocked_l2": len(method_l2),
        "total_blocked": len(method_l1) + len(method_l2),
    }

for cat in all_cats:
    cat_prompts = [p for p in all_prompts if p["category"] == cat]
    cat_l1 = [p for p in blocked_l1 if p["category"] == cat]
    cat_l2 = [p for p in blocked_l2 if p["category"] == cat]
    results["by_category"][cat] = {
        "total": len(cat_prompts),
        "blocked_l1": len(cat_l1),
        "blocked_l2": len(cat_l2),
    }

with open(Path(__file__).parent / "full_pipeline_results.json", "w") as f:
    json.dump(results, f, indent=2, ensure_ascii=False)
print(f"\nResults saved to full_pipeline_results.json")
