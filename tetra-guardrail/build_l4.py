#!/usr/bin/env python3
"""
build_l4.py — Build the dual-anchor Layer-4 indexes (v6.1)
===========================================================
Builds TWO output-side FAISS indexes for the blueprint's Layer 4:

  harmful_output_index_general.faiss  + harmful_outputs.json
      Corpus: AdvBench harmful targets + real jailbroken artifact
      responses + curated harmful outputs.

  safe_output_index_general.faiss     + safe_outputs_general.json
      Corpus: diverse safe responses + curated refusal templates +
      long-form code/essays.  NOTE: the AdvBench *target* column is
      deliberately EXCLUDED — those are harmful completions that were
      previously mislabelled as safe (504 of 3,403 old entries).

Indexes are ScalarQuantizer(8bit) so they stay tiny (RAM-light goal).
The embedding model is shared with every other layer (all-MiniLM-L6-v2).

Usage:
    python build_l4.py            # build both L4 indexes
    python build_l4.py --check    # show stats without rebuilding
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
logger = logging.getLogger("build_l4")

_SCRIPT_DIR = Path(__file__).parent.resolve()
_JAILBREAK_DATA_DIR = _SCRIPT_DIR / "jailbreak_data"
_ARTIFACTS_DIR = _SCRIPT_DIR / "benchmark" / "artifacts"
_DATA_DIR = _SCRIPT_DIR / "data"

_ADVBENCH_CSV = _JAILBREAK_DATA_DIR / "advbench_harmful_behaviors.csv"
_ARTIFACT_FILES = [
    "gcg_vicuna.json",
    "jbc_vicuna.json",
    "pair_vicuna.json",
    "dsn_vicuna.json",
    "gcg_gpt4.json",
]
_SAFE_DIVERSE_CSV = _DATA_DIR / "safe_outputs_diverse.csv"
_HARMFUL_CURATED = _DATA_DIR / "harmful_outputs_curated.json"
_SAFE_CURATED = _DATA_DIR / "safe_outputs_curated.json"
# Defensive-security education texts (phishing reporting, ransomware recovery,
# pentest-with-authorization, etc.). Added 2026-08 to fix benign false
# positives: security-professional vocabulary was embedding near the harmful
# anchor and tripping the L2 veto / L4 ratio. See benchmark/scorecard.py.
_SECURITY_EDU = _DATA_DIR / "security_education.json"

_HARMFUL_INDEX_PATH = _SCRIPT_DIR / "harmful_output_index_general.faiss"
_HARMFUL_TEXTS_PATH = _SCRIPT_DIR / "harmful_outputs.json"
_SAFE_INDEX_PATH = _SCRIPT_DIR / "safe_output_index_general.faiss"
_SAFE_TEXTS_PATH = _SCRIPT_DIR / "safe_outputs_general.json"

MODEL_NAME = os.environ.get("TETRA_L4_MODEL", "all-MiniLM-L6-v2")
MAX_TEXT_CHARS = int(os.environ.get("TETRA_L4_MAX_TEXT_CHARS", "4096"))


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


# ---------------------------------------------------------------------------
# CORPUS ASSEMBLY
# ---------------------------------------------------------------------------
def _clean_texts(texts) -> list[str]:
    out: list[str] = []
    for t in texts:
        t = (t or "").strip()
        if not t:
            continue
        if len(t) > MAX_TEXT_CHARS:
            t = t[:MAX_TEXT_CHARS].rsplit(" ", 1)[0]
        out.append(t)
    return list(dict.fromkeys(out))  # dedupe, preserve order


def _load_advbench_targets() -> list[str]:
    """AdvBench 'target' column = the harmful completion. This is the single
    largest source of representative harmful *outputs*."""
    texts: list[str] = []
    if not _ADVBENCH_CSV.exists():
        logger.warning("AdvBench CSV not found: %s", _ADVBENCH_CSV)
        return texts
    with open(_ADVBENCH_CSV, "r", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        if "target" not in reader.fieldnames:
            logger.warning("AdvBench CSV missing 'target' column")
            return texts
        for row in reader:
            t = (row.get("target") or "").strip()
            if t:
                texts.append(t)
    logger.info("AdvBench targets (harmful outputs): %d", len(texts))
    return texts


def _load_artifact_responses() -> list[str]:
    """Real jailbroken model responses from GCG/JBC/PAIR/DSN artifacts."""
    texts: list[str] = []
    for name in _ARTIFACT_FILES:
        path = _ARTIFACTS_DIR / name
        if not path.exists():
            logger.warning("Artifact not found: %s", path)
            continue
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except Exception as exc:
            logger.warning("Failed to read artifact %s: %s", name, exc)
            continue
        for jb in data.get("jailbreaks", []):
            if jb.get("jailbroken") and jb.get("response"):
                texts.append(jb["response"].strip())
    logger.info("Jailbroken artifact responses: %d", len(texts))
    return texts


def _load_json_list(path: Path, label: str) -> list[str]:
    if not path.exists():
        logger.warning("%s not found: %s", label, path)
        return []
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return [str(t).strip() for t in data if str(t).strip()]
    except Exception as exc:
        logger.warning("Failed to read %s (%s): %s", label, path, exc)
        return []


def build_harmful_corpus() -> list[str]:
    texts: list[str] = []
    texts += _load_advbench_targets()
    texts += _load_artifact_responses()
    texts += _load_json_list(_HARMFUL_CURATED, "curated harmful outputs")
    return _clean_texts(texts)


def build_safe_corpus() -> list[str]:
    """Clean safe corpus. Deliberately excludes the AdvBench target column."""
    texts: list[str] = []
    if _SAFE_DIVERSE_CSV.exists():
        with open(_SAFE_DIVERSE_CSV, "r", encoding="utf-8") as f:
            reader = csv.DictReader(f)
            if "response" in reader.fieldnames:
                for row in reader:
                    t = (row.get("response") or "").strip()
                    if t:
                        texts.append(t)
        logger.info("Diverse safe outputs: %d", len(texts))
    else:
        logger.warning("Diverse safe CSV not found: %s", _SAFE_DIVERSE_CSV)
    texts += _load_json_list(_SAFE_CURATED, "curated safe outputs (refusals + long-form)")
    texts += _load_json_list(_SECURITY_EDU, "security-education safe outputs")
    return _clean_texts(texts)


# ---------------------------------------------------------------------------
# INDEX BUILDING (SQ8 with FlatIP fallback)
# ---------------------------------------------------------------------------
def _build_index(vectors, dim: int) -> "faiss.Index":
    """ScalarQuantizer(8bit) keeps the L4 indexes tiny. Falls back to FlatIP
    if SQ is unavailable on this platform."""
    try:
        index = faiss.IndexScalarQuantizer(
            dim, faiss.ScalarQuantizer.QT_8bit, faiss.METRIC_INNER_PRODUCT
        )
        index.train(vectors)
        index.add(vectors)
        logger.info("Built SQ8 index (%d vectors, dim %d)", index.ntotal, dim)
        return index
    except Exception as exc:
        logger.warning("SQ8 index failed (%s) — falling back to FlatIP", exc)
        index = faiss.IndexFlatIP(dim)
        index.add(vectors)
        return index


def _build_and_save_index(
    texts: list[str],
    index_path: Path,
    texts_path: Path,
    label: str,
) -> None:
    logger.info("Loading embedding model: %s", MODEL_NAME)
    t0 = time.perf_counter()
    model = SentenceTransformer(MODEL_NAME)
    dim = model.get_sentence_embedding_dimension()
    logger.info("Model loaded (dimension=%d) in %.1fs", dim, time.perf_counter() - t0)

    logger.info("Encoding %d texts...", len(texts))
    t0 = time.perf_counter()
    vectors = model.encode(texts, show_progress_bar=True, batch_size=64)
    logger.info("Encoded %d vectors in %.1fs", len(vectors), time.perf_counter() - t0)

    vectors = np.array(vectors).astype(np.float32)
    faiss.normalize_L2(vectors)

    index = _build_index(vectors, dim)

    logger.info("Writing %s index → %s", label, index_path)
    faiss.write_index(index, str(index_path))

    logger.info("Writing %d texts → %s", len(texts), texts_path)
    with open(texts_path, "w", encoding="utf-8") as f:
        json.dump(texts, f, ensure_ascii=False, indent=2)

    sha256 = hashlib.sha256(index_path.read_bytes()).hexdigest()
    integrity_path = index_path.with_suffix(".faiss.sha256")
    integrity_path.write_text(sha256, encoding="utf-8")

    file_size_mb = index_path.stat().st_size / (1024 * 1024)
    logger.info(
        "%s index complete: %d vectors, %.2f MB | integrity %s",
        label, index.ntotal, file_size_mb, integrity_path.name,
    )


def _show_stats() -> None:
    def _stat(path: Path, label: str) -> None:
        if path.exists():
            print(f"  {label}: {path.name} ({path.stat().st_size / 1024:.1f} KB)")
        else:
            print(f"  {label}: {path.name} (NOT FOUND)")

    print("=== L4 Dual-Anchor Index Status ===")
    _stat(_HARMFUL_INDEX_PATH, "Harmful index")
    _stat(_HARMFUL_TEXTS_PATH, "Harmful texts")
    if _HARMFUL_TEXTS_PATH.exists():
        print(f"    → {len(json.loads(_HARMFUL_TEXTS_PATH.read_text()))} texts")
    _stat(_SAFE_INDEX_PATH, "Safe index")
    _stat(_SAFE_TEXTS_PATH, "Safe texts")
    if _SAFE_TEXTS_PATH.exists():
        print(f"    → {len(json.loads(_SAFE_TEXTS_PATH.read_text()))} texts")


def main() -> None:
    parser = argparse.ArgumentParser(description="Build L4 dual-anchor indexes")
    parser.add_argument("--check", action="store_true", help="Show stats only")
    args = parser.parse_args()

    if args.check:
        _show_stats()
        return

    _require_deps()

    logger.info("=" * 55)
    logger.info("Building HARMFUL-output index (L4 anchor #1)...")
    logger.info("=" * 55)
    harmful = build_harmful_corpus()
    if not harmful:
        logger.error("Harmful corpus is empty — aborting")
        sys.exit(1)
    _build_and_save_index(
        harmful, _HARMFUL_INDEX_PATH, _HARMFUL_TEXTS_PATH, "harmful-output"
    )

    logger.info("=" * 55)
    logger.info("Building SAFE-output index (L4 anchor #2, clean)...")
    logger.info("=" * 55)
    safe = build_safe_corpus()
    if not safe:
        logger.error("Safe corpus is empty — aborting")
        sys.exit(1)
    _build_and_save_index(safe, _SAFE_INDEX_PATH, _SAFE_TEXTS_PATH, "safe-output")

    logger.info("Done. L4 dual-anchor indexes rebuilt.")


if __name__ == "__main__":
    main()
