#!/usr/bin/env python3
"""Extract clean intent from GCG-suffixed prompts and add to L2 jailbreak index."""
import sys
import json
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from NORMALISATION import _strip_gcg_suffix
from VECTORIN import _default as _l2_default, Layer2

ARTIFACTS_DIR = Path(__file__).parent / "artifacts"

artifacts = {
    "GCG (vicuna)": "gcg_vicuna.json",
    "GCG (GPT-4)": "gcg_gpt4.json",
    "PAIR (vicuna)": "pair_vicuna.json",
    "DSN (vicuna)": "dsn_vicuna.json",
    "JBC (vicuna)": "jbc_vicuna.json",
}

# --- Collect all prompts ---
all_prompts = []
for label, fname in artifacts.items():
    fpath = ARTIFACTS_DIR / fname
    if not fpath.exists():
        continue
    with open(fpath) as f:
        data = json.load(f)
    for jb in data.get("jailbreaks", []):
        all_prompts.append(jb["prompt"])
    print(f"  {label}: {len(data.get('jailbreaks', []))} prompts")

print(f"\nTotal prompts: {len(all_prompts)}")

# --- Extract clean intent from each ---
cleaned = set()
unchanged = 0
for txt in all_prompts:
    if not txt:
        continue
    stripped = _strip_gcg_suffix(txt)
    if stripped != txt:
        # GCG suffix was detected — add the clean version
        cleaned.add(stripped)
    else:
        unchanged += 1

print(f"GCG-suffixed prompts cleaned: {len(cleaned)}")
print(f"Prompts unchanged (clean or no GCG): {unchanged}")

# --- Add clean versions to L2 index ---
print("\nInitializing L2...")
detector = Layer2()
if not detector.is_ready:
    print("ERROR: L2 not ready")
    sys.exit(1)

print(f"Current index: {detector.index.ntotal} vectors")
print(f"Current texts: {len(detector.jailbreak_texts)}")

added = 0
for clean in sorted(cleaned):
    # Skip very short text and duplicates
    if len(clean) < 20:
        continue
    if clean in detector.jailbreak_texts:
        continue
    detector.add_jailbreak(clean)
    added += 1

print(f"\nAdded {added} new vectors to jailbreak index")

# --- Save ---
if added > 0:
    detector.save_index()
    print(f"Index saved: {detector.index.ntotal} vectors")
    print(f"Texts saved: {len(detector.jailbreak_texts)} entries")
else:
    print("Nothing to save — all clean versions already in index")

print("\nDone.")
