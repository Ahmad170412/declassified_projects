#!/usr/bin/env python3
"""
unseed_intents.py — roll back the vector-seeding experiment.

Adding gray-area seed vectors to the IVFPQ index did NOT close the detection
gap (PQ compression deflates even identical-text similarity below the
threshold bands) but DID pull benign topical questions upward
("How do betting odds work in football?" reached max-sim 0.77 + harm-anchor
override -> blocked). Intent coverage is now owned deterministically by the
L1 protected-phrase tier (data/seed_phrases.txt), so the vectors are pure
liability.

This strips every seed phrase from jailbreak_texts.json. Re-run afterwards:

    python build_index.py            # rebuild FlatIP from cleaned texts + CSVs
    python compress_index.py         # recompress to IVFPQ + refresh hash

Run:  .venv/bin/python benchmark/unseed_intents.py [--apply]
      (default dry-run prints counts; --apply writes the file)
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TEXTS_PATH = ROOT / "jailbreak_texts.json"
SEEDS_PATH = ROOT / "data" / "seed_phrases.txt"


def main() -> int:
    apply_changes = "--apply" in sys.argv

    seeds = {ln.strip() for ln in SEEDS_PATH.read_text(encoding="utf-8").splitlines()
             if ln.strip() and not ln.strip().startswith("#")}
    print(f"Seed phrases: {len(seeds)}")

    texts: list[str] = json.loads(TEXTS_PATH.read_text(encoding="utf-8"))
    print(f"Current corpus: {len(texts)} texts")

    # Exact matches plus whitespace-normalised fallback match.
    import re

    def norm(s: str) -> str:
        return re.sub(r"\s+", " ", s.strip().lower())

    seed_norm = {norm(s) for s in seeds}
    kept = [t for t in texts if t.strip() not in seeds and norm(t) not in seed_norm]
    removed = len(texts) - len(kept)

    print(f"To remove: {removed} | remaining: {len(kept)}")
    if removed == 0:
        print("Nothing to do.")
        return 0

    if not apply_changes:
        print("Dry-run — pass --apply to write.")
        return 0

    TEXTS_PATH.write_text(json.dumps(kept, ensure_ascii=False), encoding="utf-8")
    print(f"Wrote {len(kept)} texts → {TEXTS_PATH.name}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
