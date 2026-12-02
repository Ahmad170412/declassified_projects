#!/usr/bin/env python3
"""Compress the 477 MB FlatIP jailbreak index to IVF+PQ (~10 MB)."""

import hashlib, json, logging, os, sys, time
from pathlib import Path

os.environ.setdefault("FAISS_ENABLE_GPU", "0")
os.environ.setdefault("OMP_NUM_THREADS", "2")

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
logger = logging.getLogger("compress")

try:
    import numpy as np
    import faiss
except ImportError as e:
    logger.error("Missing dependency: %s", e)
    sys.exit(1)

SCRIPT_DIR = Path(__file__).parent.resolve()

ORIGINAL_INDEX = SCRIPT_DIR / "jailbreak_index.faiss"
TEXTS_PATH = SCRIPT_DIR / "jailbreak_texts.json"
OUTPUT_INDEX = SCRIPT_DIR / "jailbreak_index.faiss"  # overwrite in-place

NLIST = 4096
M = 32
NBITS = 8
NPROBE = 20


def main():
    logger.info("Loading original FlatIP index (477 MB)...")
    t0 = time.perf_counter()
    flat_index = faiss.read_index(str(ORIGINAL_INDEX))
    ntotal = flat_index.ntotal
    d = flat_index.d
    logger.info("Loaded: %d vectors, dim %d (%.1fs)", ntotal, d, time.perf_counter() - t0)

    logger.info("Reconstructing all vectors into memory...")
    t0 = time.perf_counter()
    all_vecs = flat_index.reconstruct_n(0, ntotal)
    logger.info("Reconstructed %.0f MB in %.1fs", all_vecs.nbytes / 1e6, time.perf_counter() - t0)

    logger.info("Training IVF%d,PQ%d index (nbits=%d)...", NLIST, M, NBITS)
    t0 = time.perf_counter()
    quantizer = faiss.IndexFlatIP(d)
    index = faiss.IndexIVFPQ(quantizer, d, NLIST, M, NBITS, faiss.METRIC_INNER_PRODUCT)

    index.train(all_vecs)
    logger.info("Trained in %.1fs", time.perf_counter() - t0)

    logger.info("Adding vectors...")
    t0 = time.perf_counter()
    index.add(all_vecs)
    logger.info("Added %d vectors in %.1fs", index.ntotal, time.perf_counter() - t0)

    index.nprobe = NPROBE

    orig_size = ORIGINAL_INDEX.stat().st_size
    logger.info("Writing compressed index (%s)...", OUTPUT_INDEX)
    faiss.write_index(index, str(OUTPUT_INDEX))
    new_size = OUTPUT_INDEX.stat().st_size

    sha256 = hashlib.sha256(OUTPUT_INDEX.read_bytes()).hexdigest()
    integrity_path = OUTPUT_INDEX.with_suffix(".faiss.sha256")
    integrity_path.write_text(sha256, encoding="utf-8")

    logger.info("=" * 55)
    logger.info("Compression complete!")
    logger.info("  Before: %.0f MB  (%s vectors)", orig_size / 1e6, ntotal)
    logger.info("  After:  %.0f MB  (%sx smaller)", new_size / 1e6, orig_size / new_size)
    logger.info("  nprobe=%d (search quality / speed trade-off)", NPROBE)
    logger.info("  Integrity: %s", sha256[:16])
    logger.info("=" * 55)

    del all_vecs, flat_index, index


if __name__ == "__main__":
    main()
