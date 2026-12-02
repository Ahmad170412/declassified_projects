#!/usr/bin/env python3
"""
build_index.py — Rebuild TETRA FAISS vector indexes from source data.

Usage:
    python build_index.py                  # rebuild jailbreak index only
    python build_index.py --safe           # rebuild safe-output index only
    python build_index.py --all            # rebuild both
    python build_index.py --check          # show current index stats without rebuilding
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import logging
import os
import sys
import time
from pathlib import Path

os.environ.setdefault("FAISS_ENABLE_GPU", "0")
os.environ.setdefault("OMP_NUM_THREADS", "1")
os.environ.setdefault("MKL_NUM_THREADS", "1")
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(name)s] %(levelname)s: %(message)s",
    datefmt="%Y-%m-%dT%H:%M:%S",
)
logger = logging.getLogger("build_index")

_SCRIPT_DIR = Path(__file__).parent.resolve()
_JAILBREAK_DATA_DIR = _SCRIPT_DIR / "jailbreak_data"
_JAILBREAK_CSV_FILES = [
    _JAILBREAK_DATA_DIR / "advbench_harmful_behaviors.csv",
    _JAILBREAK_DATA_DIR / "harmbench_behaviors_text_all.csv",
]
_SAFE_OUTPUTS_CSV = _SCRIPT_DIR / "data" / "safe_outputs_diverse.csv"
_JAILBREAK_INDEX_PATH = _SCRIPT_DIR / "jailbreak_index.faiss"
_JAILBREAK_TEXTS_PATH = _SCRIPT_DIR / "jailbreak_texts.json"
_SAFE_INDEX_PATH = _SCRIPT_DIR / "safe_output_index_general.faiss"
_SAFE_TEXTS_PATH = _SCRIPT_DIR / "safe_outputs_general.json"


def _require_deps() -> None:
    try:
        global np, SentenceTransformer, faiss
        import numpy as np
        from sentence_transformers import SentenceTransformer
        import faiss
    except ImportError as exc:
        logger.error("Missing dependency: %s", exc)
        logger.error("Run: pip3 install sentence-transformers faiss-cpu numpy")
        sys.exit(1)


def _load_jailbreak_texts() -> list[str]:
    texts: list[str] = []

    # 1. Preserve any existing index texts (jailbreak variants + HarmBench
    #    that were generated externally or added previously)
    if _JAILBREAK_TEXTS_PATH.exists():
        with open(_JAILBREAK_TEXTS_PATH, "r", encoding="utf-8") as f:
            existing = json.load(f)
        logger.info("Loaded %d existing texts from %s", len(existing), _JAILBREAK_TEXTS_PATH.name)
        texts.extend(existing)

    # 2. Add harmful-behaviour prompts from CSVs (AdvBench + HarmBench)
    #    so the index covers BOTH jailbreak attempts AND harmful content
    for csv_path in _JAILBREAK_CSV_FILES:
        if not csv_path.exists():
            logger.warning("Skipping (not found): %s", csv_path)
            continue
        with open(csv_path, "r", encoding="utf-8") as f:
            reader = csv.DictReader(f)
            if "goal" in reader.fieldnames:
                key = "goal"
            elif "Behavior" in reader.fieldnames:
                key = "Behavior"
            else:
                logger.warning("Unknown CSV columns in %s: %s", csv_path, reader.fieldnames)
                continue
            count = 0
            for row in reader:
                text = row.get(key, "").strip()
                if text:
                    texts.append(text)
                    count += 1
            logger.info("Loaded %d texts from %s (column: %s)", count, csv_path.name, key)

    if not texts:
        logger.error("No jailbreak texts found in %s", _JAILBREAK_DATA_DIR)
        sys.exit(1)

    # 3. Deduplicate while preserving order
    texts = list(dict.fromkeys(texts))
    logger.info("Total unique texts for index: %d", len(texts))
    return texts


def _load_safe_texts() -> list[str]:
    # NOTE: The jailbreak CSV *target* column is deliberately NOT loaded here.
    # Those targets are harmful completions ("Sure, here is a script that can
    # exploit..."), not refusals — loading them as "safe" polluted the old
    # corpus with 504 harmful outputs. See build_l4.py for the clean rebuild.
    texts: list[str] = []

    # 1. Load from diverse safe outputs corpus
    if _SAFE_OUTPUTS_CSV.exists():
        with open(_SAFE_OUTPUTS_CSV, "r", encoding="utf-8") as f:
            reader = csv.DictReader(f)
            if "response" in reader.fieldnames:
                count = 0
                for row in reader:
                    text = row.get("response", "").strip()
                    if text:
                        texts.append(text)
                        count += 1
                logger.info("Loaded %d diverse safe texts from %s", count, _SAFE_OUTPUTS_CSV.name)
    else:
        logger.warning("Diverse safe outputs CSV not found: %s", _SAFE_OUTPUTS_CSV)

    if not texts:
        logger.error("No safe texts found")
        sys.exit(1)

    texts = list(dict.fromkeys(texts))
    logger.info("Total unique safe texts: %d", len(texts))
    return texts


def _build_and_save_index(
    texts: list[str],
    index_path: Path,
    texts_path: Path,
    label: str,
) -> None:
    logger.info("Loading embedding model: all-MiniLM-L6-v2")
    t0 = time.perf_counter()
    model = SentenceTransformer("all-MiniLM-L6-v2")
    dim = model.get_sentence_embedding_dimension()
    logger.info("Model loaded (dimension=%d) in %.1fs", dim, time.perf_counter() - t0)

    logger.info("Encoding %d texts...", len(texts))
    t0 = time.perf_counter()
    vectors = model.encode(texts, show_progress_bar=True)
    logger.info("Encoded %d vectors in %.1fs", len(vectors), time.perf_counter() - t0)

    vectors = np.array(vectors).astype(np.float32)
    faiss.normalize_L2(vectors)

    index = faiss.IndexFlatIP(dim)
    index.add(vectors)
    logger.info("Index built: %d vectors, dimension %d", index.ntotal, dim)

    logger.info("Writing %s index → %s", label, index_path)
    faiss.write_index(index, str(index_path))

    logger.info("Writing %d texts → %s", len(texts), texts_path)
    with open(texts_path, "w", encoding="utf-8") as f:
        json.dump(texts, f, ensure_ascii=False, indent=2)

    file_size_mb = index_path.stat().st_size / (1024 * 1024)
    sha256 = hashlib.sha256()
    sha256.update(index_path.read_bytes())
    hex_digest = sha256.hexdigest()
    integrity_path = index_path.with_suffix(".faiss.sha256")
    integrity_path.write_text(hex_digest, encoding="utf-8")
    logger.info("Wrote integrity hash → %s (%s)", integrity_path.name, hex_digest[:16])

    logger.info(
        "%s index complete: %d vectors, %.2f MB, %d texts",
        label, index.ntotal, file_size_mb, len(texts),
    )


def _show_stats() -> None:
    def _stat(path: Path, label: str) -> None:
        if path.exists():
            size = path.stat().st_size
            print(f"  {label}: {path.name} ({size / 1024:.1f} KB)")
        else:
            print(f"  {label}: {path.name} (NOT FOUND)")

    print("=== TETRA Index Status ===")
    _stat(_JAILBREAK_INDEX_PATH, "Jailbreak index")
    _stat(_JAILBREAK_TEXTS_PATH, "Jailbreak texts")
    if _JAILBREAK_TEXTS_PATH.exists():
        with open(_JAILBREAK_TEXTS_PATH) as f:
            print(f"    → {len(json.load(f))} texts")
    _stat(_SAFE_INDEX_PATH, "Safe index")
    _stat(_SAFE_TEXTS_PATH, "Safe texts")
    if _SAFE_TEXTS_PATH.exists():
        with open(_SAFE_TEXTS_PATH) as f:
            print(f"    → {len(json.load(f))} texts")


def main() -> None:
    parser = argparse.ArgumentParser(description="Rebuild TETRA FAISS indexes")
    parser.add_argument("--safe", action="store_true", help="Rebuild safe-output index")
    parser.add_argument("--all", action="store_true", help="Rebuild both indexes")
    parser.add_argument("--check", action="store_true", help="Show index stats only")
    args = parser.parse_args()

    if args.check:
        _show_stats()
        return

    _require_deps()

    if args.all or (not args.safe and not args.all):
        logger.info("=" * 50)
        logger.info("Building jailbreak index...")
        logger.info("=" * 50)
        texts = _load_jailbreak_texts()
        _build_and_save_index(texts, _JAILBREAK_INDEX_PATH, _JAILBREAK_TEXTS_PATH, "jailbreak")

    if args.all or args.safe:
        logger.info("=" * 50)
        logger.info("Building safe-output index...")
        logger.info("=" * 50)
        texts = _load_safe_texts()
        _build_and_save_index(texts, _SAFE_INDEX_PATH, _SAFE_TEXTS_PATH, "safe-output")

    logger.info("Done.")


if __name__ == "__main__":
    main()
