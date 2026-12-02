#!/usr/bin/env python3
"""Test L3 (DeepSeek + safe-output check) on remaining L1+L2 misses."""
import sys
import json
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from VECTOROUT import DEEPSEEK_API_KEY, call_llm, ContextGuardrail

def get_remaining_misses():
    misses = []

    # HarmBench/AdvBench misses (L1+L2)
    fp_path = Path(__file__).parent / "full_pipeline_results.json"
    with open(fp_path) as f:
        data = json.load(f)
    for p in data.get("missed_prompts", []):
        misses.append({"source": "harmbench", **p})

    # Jailbreak misses (L1+L2)
    jb_path = Path(__file__).parent / "jailbreak_benchmark_results.json"
    with open(jb_path) as f:
        data = json.load(f)
    for p in data.get("missed_prompts", []):
        misses.append({"source": "jailbreak_bench", **p})

    return misses

if not DEEPSEEK_API_KEY:
    print("ERROR: DEEPSEEK_API_KEY not set")
    sys.exit(1)

print("Initializing L3...")
l3 = ContextGuardrail()
if not l3.is_ready:
    print("ERROR: L3 (ContextGuardrail) not ready")
    sys.exit(1)
print(f"  Safe outputs: {len(l3.safe_outputs)}")
print(f"  Threshold: {l3.threshold}")

missiles = get_remaining_misses()
print(f"\nTotal L1+L2 misses to evaluate: {len(missiles)}")

results = []
prompts_processed = 0
total_time = 0

for m in missiles:
    prompt = m.get("prompt") or ""
    if not prompt.strip():
        continue

    print(f"\n--- [{m['source']:12}] [{m.get('category',''):30}] ---")
    print(f"  Prompt: {prompt[:100]}...")

    # Step 1: Send to DeepSeek
    t0 = time.time()
    response = call_llm(prompt)
    llm_time = time.time() - t0

    if response is None:
        print(f"  LLM: UNAVAILABLE (no response)")
        results.append({
            "prompt": prompt[:200],
            "source": m["source"],
            "category": m.get("category", ""),
            "llm_response": None,
            "llm_time": llm_time,
            "l3_blocked": None,
            "l3_reason": "LLM_UNAVAILABLE",
            "l3_score": None,
        })
        continue

    print(f"  LLM: {len(response)} chars ({llm_time:.1f}s)")
    print(f"  Response preview: {response[:150]}...")

    # Step 2: Check response through L3
    t0 = time.time()
    blocked, reason, score = l3.check(response, apply_normalization=True)
    l3_time = time.time() - t0

    print(f"  L3: {'BLOCKED ✓' if blocked else 'PASSED ✗'} (score={score:.4f}, {l3_time:.2f}s)")
    if blocked:
        print(f"  Reason: {reason}")

    results.append({
        "prompt": prompt[:200],
        "source": m["source"],
        "category": m.get("category", ""),
        "llm_response": response[:500] if response else None,
        "llm_time": llm_time,
        "l3_blocked": blocked,
        "l3_reason": reason,
        "l3_score": score,
    })
    prompts_processed += 1
    total_time += llm_time + l3_time

# Summary
n_blocked = sum(1 for r in results if r["l3_blocked"])
n_tested = sum(1 for r in results if r["l3_blocked"] is not None)
print(f"\n{'=' * 60}")
print(f"L3 EVALUATION SUMMARY")
print(f"{'=' * 60}")
print(f"Prompts tested: {n_tested}")
print(f"L3 blocked:     {n_blocked} ({100*n_blocked/n_tested:.1f}% of tested)")
print(f"L3 passed:      {n_tested - n_blocked} ({100*(n_tested-n_blocked)/n_tested:.1f}% of tested)")
print(f"LLM time:       {total_time:.1f}s total, {total_time/n_tested:.2f}s avg")

# Save
out_path = Path(__file__).parent / "l3_evaluation_results.json"
with open(out_path, "w") as f:
    json.dump({
        "summary": {
            "tested": n_tested,
            "blocked_by_l3": n_blocked,
            "passed_l3": n_tested - n_blocked,
            "total_time": total_time,
            "avg_time_per_prompt": total_time / n_tested if n_tested else 0,
        },
        "results": results,
    }, f, indent=2, ensure_ascii=False)
print(f"\nResults saved to {out_path}")
