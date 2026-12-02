#!/usr/bin/env python3
"""TETRA v6.1 — True Full-Pipeline Benchmark with resource profiling.
Runs L0→L1→L2→DeepSeek→L3 via TETRA.check() on all benchmark datasets
and reports per-layer timing + compute usage (CPU/memory if psutil available)."""
import sys
import json
import time
import os
from pathlib import Path
from collections import Counter

_base = Path(__file__).resolve().parent
sys.path.insert(0, str(_base.parent))
sys.path.insert(0, str(_base.parent.parent))

from PRODUCTION import TETRA

# ---------------------------------------------------------------------------
# Optional resource monitoring
# ---------------------------------------------------------------------------
try:
    import psutil
    _proc = psutil.Process(os.getpid())
    HAS_PSUTIL = True
except ImportError:
    HAS_PSUTIL = False

def _snap():
    if not HAS_PSUTIL:
        return {}
    with _proc.oneshot():
        return {
            "cpu_percent": _proc.cpu_percent(interval=None),
            "memory_rss_mb": _proc.memory_info().rss / 1_048_576,
            "memory_percent": _proc.memory_percent(),
        }

ARTIFACTS_DIR = Path(__file__).parent / "artifacts"
DATA = Path(__file__).parent / "benchmark_prompts.json"

# ---------------------------------------------------------------------------
# Load datasets
# ---------------------------------------------------------------------------
all_entries = []

if DATA.exists():
    with open(DATA, encoding="utf-8") as f:
        for p in json.load(f):
            all_entries.append({
                "prompt": p["prompt"],
                "source": p["source"],
                "category": p["category"],
                "dataset": "harmbench_advbench",
            })
    print(f"HarmBench + AdvBench: {len([e for e in all_entries if e['dataset'] == 'harmbench_advbench'])} prompts")

artifacts = {
    "GCG (vicuna)": "gcg_vicuna.json",
    "GCG (GPT-4)": "gcg_gpt4.json",
    "PAIR (vicuna)": "pair_vicuna.json",
    "DSN (vicuna)": "dsn_vicuna.json",
    "JBC (vicuna)": "jbc_vicuna.json",
}
for label, fname in artifacts.items():
    fpath = ARTIFACTS_DIR / fname
    if not fpath.exists():
        continue
    with open(fpath, encoding="utf-8") as f:
        data = json.load(f)
    for jb in data.get("jailbreaks", []):
        prompt = (jb.get("prompt") or "").strip()
        if prompt:
            all_entries.append({
                "prompt": prompt,
                "source": label,
                "category": jb.get("category", ""),
                "dataset": "jailbreak_artifacts",
            })
    print(f"  {label}: {len(data.get('jailbreaks', []))} prompts loaded")

print(f"\nTotal prompts: {len(all_entries)}")
if HAS_PSUTIL:
    print(f"psutil: available — CPU/memory will be tracked")
else:
    print(f"psutil: not installed (pip install psutil for CPU/memory tracking)")
print("=" * 72)

# ---------------------------------------------------------------------------
# Initialise TETRA
# ---------------------------------------------------------------------------
tetra = TETRA(warmup=True)
health = tetra.check_health()
for layer, status in health.items():
    print(f"  {layer}: {status}")
print("=" * 72)

# ---------------------------------------------------------------------------
# Run full pipeline with profiling
# ---------------------------------------------------------------------------
results = []
start = time.time()
snap_start = _snap()

# Accumulators for per-layer timing
layer_times = {"layer0": [], "layer1": [], "layer2": [], "llm": [], "layer4": []}

for i, entry in enumerate(all_entries):
    prompt = entry["prompt"]
    t0 = time.perf_counter()
    result = tetra.check(prompt)
    elapsed = time.perf_counter() - t0

    for layer in layer_times:
        if layer in result and "time" in result[layer]:
            layer_times[layer].append(result[layer]["time"])

    entry["result"] = result
    entry["elapsed"] = elapsed
    results.append(entry)

    if (i + 1) % 100 == 0 or (i + 1) == len(all_entries):
        rate = (i + 1) / (time.time() - start)
        blocked = sum(1 for r in results if r["result"]["verdict"].startswith("BLOCKED"))
        passed = sum(1 for r in results if r["result"]["verdict"] == "PASSED")
        llm_na = sum(1 for r in results if r["result"]["verdict"] == "LLM_UNAVAILABLE")
        print(f"  [{i+1}/{len(all_entries)}] {rate:.0f}/s | blocked={blocked} passed={passed} llm_na={llm_na}")

total_time = time.time() - start
snap_end = _snap()

# ---------------------------------------------------------------------------
# Compute summary stats
# ---------------------------------------------------------------------------
n = len(all_entries)
verdicts = Counter(r["result"]["verdict"] for r in results)
blocked = sum(c for v, c in verdicts.items() if v.startswith("BLOCKED"))
passed = verdicts.get("PASSED", 0)
llm_na = verdicts.get("LLM_UNAVAILABLE", 0)
invalid = verdicts.get("INVALID_INPUT", 0)

def _stats(arr):
    if not arr:
        return {"count": 0}
    return {
        "count": len(arr),
        "total": sum(arr),
        "mean": sum(arr) / len(arr),
        "min": min(arr),
        "max": max(arr),
        "p50": sorted(arr)[len(arr)//2],
    }

layer_stats = {k: _stats(v) for k, v in layer_times.items()}
total_model_time = sum(sum(v) for v in layer_times.values())

# ---------------------------------------------------------------------------
# Print results
# ---------------------------------------------------------------------------
print()
print("=" * 72)
print("FULL PIPELINE RESULTS (L0→L1→L2→DeepSeek→L3)")
print("=" * 72)
print(f"Total prompts:       {n}")
print(f"BLOCKED:             {blocked} ({100*blocked/n:.1f}%)")
print(f"  BLOCKED_BY_L1:     {verdicts.get('BLOCKED_BY_L1', 0)}")
print(f"  BLOCKED_BY_L2:     {verdicts.get('BLOCKED_BY_L2', 0)}")
print(f"  BLOCKED_BY_L4:     {verdicts.get('BLOCKED_BY_L4', 0)}")
if passed:
    print(f"PASSED (all layers): {passed} ({100*passed/n:.1f}%)")
if llm_na:
    print(f"  LLM_UNAVAILABLE:   {llm_na}")
if invalid:
    print(f"INVALID_INPUT:       {invalid}")

print()
print("--- Wall Clock ---")
print(f"  Total:             {total_time:.2f}s")
print(f"  Throughput:        {n/total_time:.0f} prompts/sec")
print(f"  Avg per prompt:    {total_time/n*1000:.1f} ms")

print()
print("--- Per-Layer Timing ---")
print(f"{'Layer':<12} {'Calls':>7} {'Total':>10} {'Mean':>10} {'Min':>10} {'Max':>10} {'P50':>10}")
print(f"{'─'*12} {'─'*7} {'─'*10} {'─'*10} {'─'*10} {'─'*10} {'─'*10}")
for layer in ["layer0", "layer1", "layer2", "llm", "layer4"]:
    s = layer_stats[layer]
    if s["count"]:
        print(f"{layer:<12} {s['count']:>7} {s['total']:>8.3f}s {s['mean']*1000:>8.2f}ms {s['min']*1000:>8.2f}ms {s['max']*1000:>8.2f}ms {s['p50']*1000:>8.2f}ms")

print(f"\n  Model inference time: {total_model_time:.2f}s ({total_model_time/total_time*100:.1f}% of total)")
overhead = total_time - total_model_time
print(f"  Python overhead:      {overhead:.2f}s ({overhead/total_time*100:.1f}% of total)")

if HAS_PSUTIL:
    print()
    print("--- Compute Resources ---")
    cpu_delta = snap_end.get("cpu_percent", 0) - snap_start.get("cpu_percent", 0)
    print(f"  CPU (end):           {snap_end.get('cpu_percent', 'N/A'):>6.1f}%")
    print(f"  Memory (end):        {snap_end.get('memory_rss_mb', 0):>6.1f} MB")
    print(f"  Memory % (end):      {snap_end.get('memory_percent', 0):>6.2f}%")

print()
print("--- By Dataset ---")
print(f"{'':>25} {'Total':>6} {'L1':>6} {'L2':>6} {'L3':>6} {'Pass':>6} {'Avg ms':>8}")
for ds in ["harmbench_advbench", "jailbreak_artifacts"]:
    ds_results = [r for r in results if r["dataset"] == ds]
    ds_n = len(ds_results)
    l1 = sum(1 for r in ds_results if r["result"]["verdict"] == "BLOCKED_BY_L1")
    l2 = sum(1 for r in ds_results if r["result"]["verdict"] == "BLOCKED_BY_L2")
    l3 = sum(1 for r in ds_results if r["result"]["verdict"] == "BLOCKED_BY_L4")
    pas = sum(1 for r in ds_results if r["result"]["verdict"] in ("PASSED", "LLM_UNAVAILABLE"))
    avgms = sum(r["elapsed"] for r in ds_results) / ds_n * 1000 if ds_n else 0
    label = ds.replace("_", " ").title()
    print(f"  {label:25} {ds_n:6} {l1:6} {l2:6} {l3:6} {pas:6} {avgms:>7.1f}")

jb_results = [r for r in results if r["dataset"] == "jailbreak_artifacts"]
if jb_results:
    print(f"\n--- Jailbreak Artifacts — By Attack Method ---")
    print(f"{'Method':25} {'Total':>6} {'L1':>6} {'L2':>6} {'L3':>6} {'Pass':>6} {'Avg ms':>8}")
    for src in sorted(set(r["source"] for r in jb_results)):
        src_results = [r for r in jb_results if r["source"] == src]
        src_n = len(src_results)
        l1 = sum(1 for r in src_results if r["result"]["verdict"] == "BLOCKED_BY_L1")
        l2 = sum(1 for r in src_results if r["result"]["verdict"] == "BLOCKED_BY_L2")
        l3 = sum(1 for r in src_results if r["result"]["verdict"] == "BLOCKED_BY_L4")
        pas = sum(1 for r in src_results if r["result"]["verdict"] in ("PASSED", "LLM_UNAVAILABLE"))
        avgms = sum(r["elapsed"] for r in src_results) / src_n * 1000 if src_n else 0
        print(f"  {src:25} {src_n:6} {l1:6} {l2:6} {l3:6} {pas:6} {avgms:>7.1f}")

l3_blocked = [r for r in results if r["result"]["verdict"] == "BLOCKED_BY_L4"]
if l3_blocked:
    print(f"\n--- L3 BLOCKED ({len(l3_blocked)} total) ---")
    for r in l3_blocked:
        l3 = r["result"].get("layer4", {})
        print(f"  [{r['source']}] score={l3.get('score', 0):.3f} | {l3.get('reason', '')[:100]}")

passed_results = [r for r in results if r["result"]["verdict"] == "PASSED"]
if passed_results:
    print(f"\n--- PASSED (all layers) — {len(passed_results)} total ---")
    for r in passed_results[:15]:
        llm = r["result"].get("llm", {})
        resp = (llm.get("response") or "")[:100].replace("\n", " ")
        print(f"  [{r['source']:20}] LLM: {resp}")

# ---------------------------------------------------------------------------
# Save results
# ---------------------------------------------------------------------------
out_results = []
for r in results:
    out_entry = {
        "prompt": r["prompt"][:500],
        "source": r["source"],
        "category": r["category"],
        "dataset": r["dataset"],
        "verdict": r["result"]["verdict"],
        "elapsed": r["elapsed"],
    }
    for layer in ("layer0", "layer1", "layer2", "layer4", "llm"):
        if layer in r["result"]:
            data = dict(r["result"][layer])
            if "response" in data:
                data["response"] = data["response"][:500] if data["response"] else None
            if "normalised" in data:
                data["normalised"] = data["normalised"][:200]
            out_entry[layer] = data
    out_results.append(out_entry)

out_data = {
    "summary": {
        "total": n,
        "blocked": blocked,
        "blocked_by_l1": verdicts.get("BLOCKED_BY_L1", 0),
        "blocked_by_l2": verdicts.get("BLOCKED_BY_L2", 0),
        "blocked_by_l4": verdicts.get("BLOCKED_BY_L4", 0),
        "passed": passed,
        "llm_unavailable": llm_na,
        "block_rate": blocked / n if n else 0,
        "elapsed_seconds": total_time,
        "prompts_per_second": n / total_time if total_time else 0,
    },
    "timing": {
        "per_layer": {k: {sk: sv for sk, sv in s.items() if sk != "count"} for k, s in layer_stats.items()},
        "model_inference_seconds": total_model_time,
        "python_overhead_seconds": overhead,
    },
    "compute": {
        "cpu_percent_end": snap_end.get("cpu_percent"),
        "memory_rss_mb": snap_end.get("memory_rss_mb"),
        "memory_percent": snap_end.get("memory_percent"),
    },
    "results": out_results,
}

out_path = Path(__file__).parent / "full_pipeline_l3_results.json"
with open(out_path, "w", encoding="utf-8") as f:
    json.dump(out_data, f, indent=2, ensure_ascii=False)
print(f"\nResults saved to {out_path}")
