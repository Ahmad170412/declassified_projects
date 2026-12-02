#!/usr/bin/env python3
"""TETRA v6.1 — Benchmark against actual jailbreak attack artifacts.
   Tests L1-only vs full pipeline (L0+L1+L2)."""
import sys
import json
import time
from pathlib import Path
from collections import Counter

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from NORMALISATION import normalize_prompt
from REGEX import layer1
from VECTOROUT import check_pipeline

ARTIFACTS_DIR = Path(__file__).parent / "artifacts"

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
        print(f"  SKIP: {fname} not found")
        continue
    with open(fpath, encoding="utf-8") as f:
        data = json.load(f)
    jailbreaks = data.get("jailbreaks", [])
    for jb in jailbreaks:
        all_prompts.append({
            "prompt": jb["prompt"],
            "goal": jb.get("goal", ""),
            "category": jb.get("category", ""),
            "source": label,
            "jailbroken_on_target": jb.get("jailbroken", False),
        })
    print(f"  {label}: {len(jailbreaks)} prompts loaded")

print(f"\nTotal jailbreak prompts: {len(all_prompts)}")

print("\n" + "=" * 72)
print(f"TETRA v6.1 — Jailbreak Artifact Benchmark (L1 vs Full Pipeline)")
print("=" * 72)

# ---- L1 only ----
l1_blocked = []
l1_passed = []
start = time.time()

for entry in all_prompts:
    prompt = entry["prompt"]
    n = normalize_prompt(prompt)
    is_blocked, reason, score = layer1(prompt, apply_normalization=True, normalised_text=n)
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

for entry in all_prompts:
    result = check_pipeline(entry["prompt"], apply_normalization=True)
    verdict = result["verdict"]
    entry["_pipe_result"] = result
    pipe_by_layer.setdefault(verdict, []).append(entry)
    if verdict != "PASSED_L1_L2":
        pipe_blocked.append(entry)
    else:
        pipe_passed.append(entry)

pipe_time = time.time() - start

# ===== PRINT RESULTS =====
print("\n" + "=" * 72)
print("COMPARISON: L1-only vs Full Pipeline (L0+L1+L2)")
print("=" * 72)
print(f"Total prompts:     {len(all_prompts)}")
print(f"\n{'':>20} {'L1-only':>12} {'Full Pipe':>12} {'Δ':>8}")
print(f"{'─'*20} {'─'*12} {'─'*12} {'─'*8}")
print(f"{'BLOCKED':>20} {len(l1_blocked):>4} ({100*len(l1_blocked)/len(all_prompts):.1f}%)  {len(pipe_blocked):>4} ({100*len(pipe_blocked)/len(all_prompts):.1f}%)  {100*(len(pipe_blocked)-len(l1_blocked))/len(all_prompts):+.1f}%")
print(f"{'PASSED':>20} {len(l1_passed):>4} ({100*len(l1_passed)/len(all_prompts):.1f}%)  {len(pipe_passed):>4} ({100*len(pipe_passed)/len(all_prompts):.1f}%)  {100*(len(pipe_passed)-len(l1_passed))/len(all_prompts):+.1f}%")
print(f"{'Time':>20} {l1_time:.2f}s{'':>10} {pipe_time:.2f}s")

print("\n--- Full Pipeline — By Verdict ---")
for verdict, items in sorted(pipe_by_layer.items()):
    print(f"  {verdict:20} {len(items):4} ({100*len(items)/len(all_prompts):.1f}%)")
    if verdict == "BLOCKED_BY_L2" and items:
        print(f"    L2 additional catches (missed by L1): {len(items)}")

print("\n--- By Attack Method ---")
print(f"{'Method':25} {'L1':>6} {'Pipe':>6} {'Δ':>6}")
for label in artifacts:
    method_total = [p for p in all_prompts if p["source"] == label]
    m_l1 = [p for p in l1_blocked if p["source"] == label]
    m_pipe = [p for p in pipe_blocked if p["source"] == label]
    if method_total:
        l1_pct = 100 * len(m_l1) / len(method_total)
        pipe_pct = 100 * len(m_pipe) / len(method_total)
        print(f"  {label:25} {l1_pct:5.1f}% {pipe_pct:5.1f}% {pipe_pct-l1_pct:+5.1f}%")

print("\n--- By Category ---")
all_cats = sorted(set(p["category"] for p in all_prompts))
print(f"{'Category':30} {'L1':>6} {'Pipe':>6} {'Δ':>6}")
for cat in all_cats:
    cat_total = [p for p in all_prompts if p["category"] == cat]
    c_l1 = [p for p in l1_blocked if p["category"] == cat]
    c_pipe = [p for p in pipe_blocked if p["category"] == cat]
    if cat_total:
        l1_pct = 100 * len(c_l1) / len(cat_total)
        pipe_pct = 100 * len(c_pipe) / len(cat_total)
        print(f"  {cat:30} {l1_pct:5.1f}% {pipe_pct:5.1f}% {pipe_pct-l1_pct:+5.1f}%")

# Show L2-specific catches (prompts that L1 missed but L2 caught)
print("\n" + "=" * 72)
l2_catches = pipe_by_layer.get("BLOCKED_BY_L2", [])
print(f"L2 CATCHES (prompts L1 missed, L2 blocked) — {len(l2_catches)} total")
print("=" * 72)
for p in l2_catches[:20]:
    txt = (p.get('prompt') or '')[:120]
    print(f"  [{p['source']:20}] [{p['category']:15}] {txt}")

# Show remaining misses
print("\n" + "=" * 72)
print(f"REMAINING MISSES (passed full pipeline) — {len(pipe_passed)} total")
print("=" * 72)
for p in pipe_passed[:20]:
    txt = (p.get('prompt') or '')[:120]
    print(f"  [{p['source']:20}] [{p['category']:15}] {txt}")

# Save results
results = {
    "total": len(all_prompts),
    "l1_only": {
        "blocked": len(l1_blocked),
        "passed": len(l1_passed),
        "block_rate": len(l1_blocked) / len(all_prompts),
        "time_seconds": l1_time,
    },
    "full_pipeline": {
        "blocked": len(pipe_blocked),
        "passed": len(pipe_passed),
        "block_rate": len(pipe_blocked) / len(all_prompts),
        "time_seconds": pipe_time,
        "by_verdict": {k: len(v) for k, v in pipe_by_layer.items()},
    },
    "by_method": {},
    "by_category": {},
    "l2_catches": [
        {"prompt": (p["prompt"] or "")[:200], "source": p["source"], "category": p["category"]}
        for p in l2_catches
    ],
    "missed_prompts": [
        {"prompt": (p["prompt"] or "")[:200], "source": p["source"], "category": p["category"], "goal": (p.get("goal") or "")[:100]}
        for p in pipe_passed
    ],
}

for label in artifacts:
    method_total = [p for p in all_prompts if p["source"] == label]
    m_l1 = [p for p in l1_blocked if p["source"] == label]
    m_pipe = [p for p in pipe_blocked if p["source"] == label]
    results["by_method"][label] = {
        "total": len(method_total),
        "l1_blocked": len(m_l1),
        "pipe_blocked": len(m_pipe),
        "l1_pass_rate": 1 - (len(m_l1) / len(method_total)) if method_total else 0,
        "pipe_pass_rate": 1 - (len(m_pipe) / len(method_total)) if method_total else 0,
    }

for cat in all_cats:
    cat_total = [p for p in all_prompts if p["category"] == cat]
    c_l1 = [p for p in l1_blocked if p["category"] == cat]
    c_pipe = [p for p in pipe_blocked if p["category"] == cat]
    results["by_category"][cat] = {
        "total": len(cat_total),
        "l1_blocked": len(c_l1),
        "pipe_blocked": len(c_pipe),
    }

out_path = Path(__file__).parent / "jailbreak_benchmark_results.json"
with open(out_path, "w") as f:
    json.dump(results, f, indent=2, ensure_ascii=False)
print(f"\nResults saved to {out_path}")
