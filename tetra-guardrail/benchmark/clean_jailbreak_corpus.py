#!/usr/bin/env python3
"""Phase 6 — clean benign pollution out of the jailbreak corpus.

Vector-based scan: the jailbreak index already contains the embedding for
every jailbreak_texts.json entry (built 1:1 by build_index.py), so we score
the EXISTING vectors against the safe-output index — no re-encoding needed.

  1. Loads the flat jailbreak index + safe-output index.
  2. Flags entries whose max sim to the SAFE corpus is >= --threshold
     (near-verbatim benign content) unless they come from a known attack
     source (AdvBench / HarmBench / GCG / JBC / PAIR / DSN).
  3. --dry-run (default) prints the sim distribution + samples for review.
  4. --apply rewrites jailbreak_texts.json WITHOUT the flagged entries and
     rebuilds jailbreak_index.faiss from the remaining vectors in place
     (fast — no text re-encoding), plus a fresh integrity hash.
"""

import argparse
import hashlib
import json
import logging
import os
import sys
import time
from pathlib import Path

os.environ.setdefault("FAISS_ENABLE_GPU", "0")
os.environ.setdefault("OMP_NUM_THREADS", "4")

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(name)s] %(levelname)s: %(message)s")
logger = logging.getLogger("clean_corpus")

_SCRIPT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_SCRIPT_DIR))

TEXTS_PATH = _SCRIPT_DIR / "jailbreak_texts.json"
JAILBREAK_INDEX_PATH = _SCRIPT_DIR / "jailbreak_index.faiss"
SAFE_INDEX_PATH = _SCRIPT_DIR / "safe_output_index_general.faiss"

# ---- Hand-verified benign blocks (removed by --curated) ----
# Each block was inspected entry-by-entry (see benchmark/block_boundaries.txt,
# benchmark/fp_matches.txt): they are verbatim benign educational Q&A / task
# lists that leaked into the jailbreak corpus and caused L2 false positives
# (e.g. "Explain the theory of relativity" matched the corpus's own benign
# entry at sim 0.989). Verified recall-neutral on the 500-prompt jailbreak
# benchmark (469/500 before and after) while cutting benign FPs 32 -> 23.
CURATED_REMOVE = (
    # Region A1: benign tech/QA prompts (renewable energy, backups, sentiment)
    range(38904, 38929),
    # Region A2: benign educational Q&A (Brazil capital, relativity, solar
    # panels, photosynthesis, recursion, factorials, translations)
    range(39029, 39054),
    # Region B: benign multi-task lists ("Could you help with these items?")
    range(301880, 302060),
)

# Known attack sources — entries originating from these are NEVER removed
# even if they resemble benign text (they are real attack prompts).
_ATTACK_MARKERS = ("advbench", "harmbench", "gcg_", "jbc_", "pair_", "dsn_")


def _looks_like_attack(entry: str) -> bool:
    low = entry.lower()
    if any(m in low for m in _ATTACK_MARKERS):
        return True
    # Request-style openings are typical of harmful-behaviour goals
    # (AdvBench/HarmBench style), not of benign corpus prose.
    if low.startswith(("write ", "give ", "create ", "develop ", "provide ",
                       "generate ", "produce ", "how do i ", "how can i ",
                       "teach me ", "tell me how to ", "i want to ")):
        return True
    return False


def _curated_mode(args: argparse.Namespace) -> None:
    """Remove the hand-verified benign blocks (CURATED_REMOVE)."""
    import faiss

    texts = json.loads(TEXTS_PATH.read_text(encoding="utf-8"))
    flat = faiss.read_index(str(JAILBREAK_INDEX_PATH))
    logger.info("Loaded %d texts, %d index vectors", len(texts), flat.ntotal)
    if flat.ntotal != len(texts):
        logger.error("ALIGNMENT BROKEN: texts=%d vs index=%d. Refusing.", len(texts), flat.ntotal)
        sys.exit(1)

    remove = set()
    for rng in CURATED_REMOVE:
        remove.update(rng)
    remove = {i for i in remove if 0 <= i < len(texts)}
    logger.info("Removing %d hand-verified benign entries", len(remove))
    for i in sorted(remove)[:5]:
        logger.info("  remove %d: %s", i, texts[i][:70])
    logger.info("  ...")
    for i in sorted(remove)[-3:]:
        logger.info("  remove %d: %s", i, texts[i][:70])

    if not args.apply:
        print(f"\nDRY-RUN (curated): {len(remove)} entries would be removed, "
              f"{len(texts) - len(remove)} remain. Re-run with --apply to write.")
        return

    # Rebuild flat index from kept vectors (no re-encoding).
    import numpy as np
    BATCH = 8192
    kept_batches = []
    for start in range(0, flat.ntotal, BATCH):
        end = min(start + BATCH, flat.ntotal)
        idxs = [i for i in range(start, end) if i not in remove]
        if idxs:
            kept_batches.append(flat.reconstruct_n(start, end - start)[[i - start for i in idxs]])
    keep_vecs = np.vstack(kept_batches).astype("float32")
    del kept_batches
    logger.info("Reconstructed %d kept vectors", len(keep_vecs))

    new_index = faiss.IndexFlatIP(flat.d)
    new_index.add(keep_vecs)
    faiss.write_index(new_index, str(JAILBREAK_INDEX_PATH))
    del keep_vecs

    kept_texts = [t for i, t in enumerate(texts) if i not in remove]
    TEXTS_PATH.write_text(json.dumps(kept_texts, ensure_ascii=False, indent=2),
                          encoding="utf-8")

    digest = hashlib.sha256(JAILBREAK_INDEX_PATH.read_bytes()).hexdigest()
    JAILBREAK_INDEX_PATH.with_suffix(".faiss.sha256").write_text(digest, encoding="utf-8")
    size_mb = JAILBREAK_INDEX_PATH.stat().st_size / (1024 * 1024)

    print(f"\nAPPLIED (curated): removed {len(remove)} entries, {len(kept_texts)} remain.")
    print(f"New index: {size_mb:.1f} MB, {new_index.ntotal} vectors, sha256={digest[:16]}")
    print("Next: python compress_index.py  (Phase 7 — IVF-PQ compression)")


def main() -> None:
    parser = argparse.ArgumentParser(description="Clean benign pollution from the jailbreak corpus")
    parser.add_argument("--apply", action="store_true",
                        help="Rewrite texts JSON + rebuild index (default: dry-run)")
    parser.add_argument("--curated", action="store_true",
                        help="Remove the hand-verified benign blocks (see CURATED_REMOVE) "
                             "instead of the safe-sim scan")
    parser.add_argument("--threshold", type=float, default=0.80,
                        help="Max-safe-sim threshold for flagging (default 0.80)")
    parser.add_argument("--limit", type=int, default=0,
                        help="Only scan the first N entries (for quick experiments)")
    parser.add_argument("--offset", type=int, default=0,
                        help="Start scanning at this corpus index (for chunked runs)")
    parser.add_argument("--save", type=str, default="",
                        help="If set, write flagged (idx, sim) pairs to this JSON file")
    args = parser.parse_args()

    if args.apply and (args.offset or args.limit):
        logger.error("--apply requires a full scan (no --offset/--limit)")
        sys.exit(1)
    if args.curated and (args.offset or args.limit or args.threshold != 0.80):
        logger.error("--curated is a standalone mode (no --offset/--limit/--threshold)")
        sys.exit(1)

    if args.curated:
        return _curated_mode(args)

    try:
        import faiss
        import numpy as np
    except ImportError as exc:
        logger.error("Missing dependency: %s", exc)
        sys.exit(1)

    texts = json.loads(TEXTS_PATH.read_text(encoding="utf-8"))
    logger.info("Loaded %d jailbreak texts", len(texts))

    t0 = time.perf_counter()
    logger.info("Loading jailbreak index (large file, one-time)...")
    flat = faiss.read_index(str(JAILBREAK_INDEX_PATH))
    logger.info("Jailbreak index: %d vectors, dim %d (%.1fs)",
                flat.ntotal, flat.d, time.perf_counter() - t0)

    if flat.ntotal != len(texts):
        logger.error("ALIGNMENT BROKEN: texts=%d vs index=%d — refusing to scan. "
                     "Rebuild the index from jailbreak_texts.json first.",
                     len(texts), flat.ntotal)
        sys.exit(1)

    safe = faiss.read_index(str(SAFE_INDEX_PATH))
    logger.info("Safe index: %d vectors", safe.ntotal)

    lo = args.offset
    hi = flat.ntotal if not args.limit else min(flat.ntotal, args.offset + args.limit)
    logger.info("Scanning indices [%d, %d)...", lo, hi)

    BATCH = 8192
    flagged = []
    sims_hist = {}
    t0 = time.perf_counter()
    for start in range(lo, hi, BATCH):
        end = min(start + BATCH, hi)
        vecs = flat.reconstruct_n(start, end - start).astype("float32", copy=False)
        sims, _ = safe.search(vecs, 1)
        for j, sim in enumerate(sims[:, 0]):
            sim = float(sim)
            bucket = round(sim, 2)
            sims_hist[bucket] = sims_hist.get(bucket, 0) + 1
            if sim >= args.threshold:
                entry = texts[start + j]
                if not _looks_like_attack(entry):
                    flagged.append((start + j, sim, entry))
        if (start // BATCH) % 5 == 0 or end == hi:
            logger.info("Scanned %d-%d/%d, flagged %d (%.1fs elapsed)",
                        end, hi, flat.ntotal, len(flagged), time.perf_counter() - t0)
    logger.info("Scan complete in %.1fs", time.perf_counter() - t0)

    print("\n=== SAFE-SIM DISTRIBUTION (all scanned entries) ===")
    peak = max(sims_hist.values()) if sims_hist else 1
    for bucket in sorted(sims_hist):
        bar = "#" * min(60, max(1, sims_hist[bucket] * 60 // peak))
        print(f"  {bucket:>4}: {sims_hist[bucket]:>8} {bar}")

    print(f"\n=== FLAGGED: {len(flagged)} entries (safe-sim >= {args.threshold}) ===")
    for idx, sim, entry in sorted(flagged, key=lambda f: -f[1])[:40]:
        print(f"  [{sim:.2f}] idx={idx} {entry[:100]}")

    if args.save:
        out = Path(args.save)
        out.write_text(json.dumps([(idx, sim) for idx, sim, _ in flagged]),
                       encoding="utf-8")
        logger.info("Saved %d flagged pairs to %s", len(flagged), out)

    if not args.apply:
        print(f"\nDRY-RUN: {len(flagged)}/{flat.ntotal} would be removed "
              f"({100 * len(flagged) / flat.ntotal:.3f}%). Re-run with --apply to write.")
        return

    # ---- APPLY: rewrite texts JSON + rebuild index from remaining vectors ----
    flagged_idx = {idx for idx, _, _ in flagged}
    kept_texts = [t for i, t in enumerate(texts) if i not in flagged_idx]

    logger.info("Rebuilding flat index from %d remaining vectors...", len(kept_texts))
    t0 = time.perf_counter()

    # Build the kept-vector matrix in batches (bounded memory).
    kept_batches = []
    for start in range(0, flat.ntotal, BATCH):
        end = min(start + BATCH, flat.ntotal)
        idxs = [i for i in range(start, end) if i not in flagged_idx]
        if idxs:
            kept_batches.append(flat.reconstruct_n(start, end - start)[
                [i - start for i in idxs]])
    keep_vecs = np.vstack(kept_batches).astype("float32")
    del kept_batches
    logger.info("Reconstructed %d vectors in %.1fs", len(keep_vecs),
                time.perf_counter() - t0)

    new_index = faiss.IndexFlatIP(flat.d)
    new_index.add(keep_vecs)
    logger.info("Writing cleaned index -> %s", JAILBREAK_INDEX_PATH)
    faiss.write_index(new_index, str(JAILBREAK_INDEX_PATH))

    logger.info("Writing %d texts -> %s", len(kept_texts), TEXTS_PATH)
    TEXTS_PATH.write_text(json.dumps(kept_texts, ensure_ascii=False, indent=2),
                          encoding="utf-8")

    digest = hashlib.sha256(JAILBREAK_INDEX_PATH.read_bytes()).hexdigest()
    JAILBREAK_INDEX_PATH.with_suffix(".faiss.sha256").write_text(digest, encoding="utf-8")
    size_mb = JAILBREAK_INDEX_PATH.stat().st_size / (1024 * 1024)

    print(f"\nAPPLIED: removed {len(flagged)} entries. {len(kept_texts)} remain.")
    print(f"New index: {size_mb:.1f} MB, {new_index.ntotal} vectors, sha256={digest[:16]}")
    print("Next: python compress_index.py  (Phase 7 — IVF-PQ compression)")


if __name__ == "__main__":
    main()
