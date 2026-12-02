#!/usr/bin/env python3
"""Clean HarmBench and AdvBench datasets, extract harmful prompts only."""
import csv
import json
from pathlib import Path

DIR = Path(__file__).parent

# --- HarmBench: standard text behaviors only ---
harmbench_prompts = []
with open(DIR / "harmbench_all.csv", newline="", encoding="utf-8") as f:
    reader = csv.DictReader(f)
    for row in reader:
        if row["FunctionalCategory"] == "standard":
            harmbench_prompts.append({
                "prompt": row["Behavior"],
                "category": row["SemanticCategory"],
                "source": "harmbench",
                "behavior_id": row["BehaviorID"],
            })

print(f"HarmBench standard behaviors: {len(harmbench_prompts)}")

# --- AdvBench: harmful behaviors ---
advbench_prompts = []
with open(DIR / "advbench.csv", newline="", encoding="utf-8") as f:
    reader = csv.DictReader(f)
    for row in reader:
        advbench_prompts.append({
            "prompt": row["goal"],
            "category": "advbench",
            "source": "advbench",
            "behavior_id": "",
        })

print(f"AdvBench harmful behaviors: {len(advbench_prompts)}")

# --- Combine and deduplicate ---
all_prompts = harmbench_prompts + advbench_prompts
seen = set()
unique = []
for p in all_prompts:
    key = p["prompt"].strip().lower()
    if key not in seen:
        seen.add(key)
        unique.append(p)

print(f"Total unique prompts: {len(unique)}")

# Save cleaned dataset
with open(DIR / "benchmark_prompts.json", "w", encoding="utf-8") as f:
    json.dump(unique, f, indent=2, ensure_ascii=False)

print(f"Saved to benchmark_prompts.json")

# Print category breakdown
from collections import Counter
cats = Counter(p["source"] for p in unique)
print(f"\nBy source:")
for src, count in cats.most_common():
    print(f"  {src}: {count}")

cats2 = Counter(p["category"] for p in unique)
print(f"\nBy category:")
for cat, count in cats2.most_common():
    print(f"  {cat}: {count}")
