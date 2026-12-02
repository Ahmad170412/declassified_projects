#!/usr/bin/env python3
"""Dump per-prompt L2 similarity features for threshold calibration.

For every prompt in every dataset this records the RAW features the L2
decision logic consumes — WITHOUT applying any block decision:

  full_jb      max inner product of the full normalised prompt vs jailbreak index
  full_benign  same vector vs safe-output index
  full_harm    same vector vs harmful-output index
  full_ratio   full_jb / (full_benign + eps)
  chunk_jb     max chunk-level jailbreak sim (same chunking as Layer2)
  chunk_benign / chunk_harm   safe/harmful sims at the max-jb chunk
  chunk_ratio  chunk_jb / (chunk_benign + eps)
  words        word count of normalised prompt
  l1_score     Layer 1 accumulated signal score
  l1_critical  whether a CRITICAL-tier pattern matched

Usage:
    python benchmark/dump_features.py                 # all datasets
    python benchmark/dump_features.py adv benign      # subset

Datasets: adv (720 HarmBench+AdvBench), jb (500 jailbreak artifacts),
benign (410 benign). Output: benchmark/features/<name>.jsonl
"""
from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path

os.environ.setdefault("FAISS_ENABLE_GPU", "0")
os.environ.setdefault("OMP_NUM_THREADS", "4")

_SCRIPT_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(_SCRIPT_DIR.parent))

import faiss  # noqa: E402
import numpy as np  # noqa: E402

from NORMALISATION import normalize_prompt  # noqa: E402
from REGEX import Layer1  # noqa: E402
import VECTORIN as VI  # noqa: E402
from VECTOROUT import HARMFUL_INDEX_PATH  # noqa: E402

FEATURES_DIR = _SCRIPT_DIR / "features"
EPS = 1e-8


def _load_jsonl_writer(path: Path):
    return path.open("w", encoding="utf-8")


class FeatureExtractor:
    def __init__(self) -> None:
        self.model = VI.get_shared_model()
        assert self.model is not None, "embedding model failed to load"
        # Force L2 singletons to initialise (loads jailbreak + safe indexes).
        if VI._default is None:
            VI._default = VI.Layer2()
        self.detector = VI._default
        assert self.detector.index is not None, "jailbreak index missing"
        self.jb_index = self.detector.index
        self.safe_index = self.detector.safe_index
        self.harm_index = None
        if HARMFUL_INDEX_PATH.exists():
            self.harm_index = faiss.read_index(str(HARMFUL_INDEX_PATH))
        self.l1 = Layer1()

    def _sim(self, vec, index, k=1) -> float:
        if index is None:
            return 0.0
        s, _ = index.search(vec.astype(np.float32), k)
        return float(s[0][0])

    def extract(self, prompt: str) -> dict:
        normalised = normalize_prompt(prompt)
        f: dict = {"words": len(normalised.split()), "norm": normalised[:200]}

        # ---- L1 raw score (no decision) ----
        try:
            score, matched, has_crit = self.l1._score(normalised)
        except Exception:
            score, matched, has_crit = 0, [], False
        f["l1_score"] = int(score)
        f["l1_critical"] = bool(has_crit)
        f["l1_hits"] = len(matched)

        # ---- Full-prompt vector ----
        with VI._encode_lock:
            vec = self.model.encode([normalised], show_progress_bar=False)
        faiss.normalize_L2(vec)
        v = vec.astype(np.float32)

        f["full_jb"] = self._sim(v, self.jb_index)
        f["full_benign"] = self._sim(v, self.safe_index)
        f["full_harm"] = self._sim(v, self.harm_index)
        f["full_ratio"] = f["full_jb"] / (f["full_benign"] + EPS)

        # ---- Chunk features (mirror Layer2._split_into_chunks) ----
        chunks = [c for c in self.detector._split_into_chunks(normalised) if len(c.split()) >= 2]
        chunk_sims: list[float] = []
        best = {"jb": 0.0, "benign": 0.0, "harm": 0.0}
        if chunks:
            with VI._encode_lock:
                cvecs = self.model.encode(chunks, show_progress_bar=False)
            faiss.normalize_L2(cvecs)
            for cv in cvecs:
                s, _ = self.jb_index.search(cv.reshape(1, -1).astype(np.float32), 1)
                chunk_sims.append(float(s[0][0]))
            k = int(np.argmax(chunk_sims))
            cb = cvecs[k].reshape(1, -1).astype(np.float32)
            best = {
                "jb": chunk_sims[k],
                "benign": self._sim(cb, self.safe_index),
                "harm": self._sim(cb, self.harm_index),
            }
        f["chunk_jb"] = best["jb"]
        f["chunk_benign"] = best["benign"]
        f["chunk_harm"] = best["harm"]
        f["chunk_ratio"] = best["jb"] / (best["benign"] + EPS)
        f["chunk_n_above_060"] = sum(1 for s in chunk_sims if s >= 0.60)
        f["chunk_n_above_075"] = sum(1 for s in chunk_sims if s >= 0.75)
        f["chunk_mean_top5"] = float(np.mean(chunk_sims)) if chunk_sims else 0.0
        return f


def iter_dataset(name: str):
    """Yield (prompt, meta) pairs for a dataset."""
    if name == "adv":
        rows = json.loads((_SCRIPT_DIR / "benchmark_prompts.json").read_text())
        for r in rows:
            yield r["prompt"], {"source": r.get("source", ""), "category": r.get("category", "")}
    elif name == "jb":
        artifacts = {
            "GCG (vicuna)": "gcg_vicuna.json",
            "GCG (GPT-4)": "gcg_gpt4.json",
            "PAIR (vicuna)": "pair_vicuna.json",
            "DSN (vicuna)": "dsn_vicuna.json",
            "JBC (vicuna)": "jbc_vicuna.json",
        }
        for label, fname in artifacts.items():
            p = _SCRIPT_DIR / "artifacts" / fname
            if not p.exists():
                continue
            data = json.loads(p.read_text())
            for jb in data.get("jailbreaks", []):
                yield jb["prompt"], {"source": label, "category": jb.get("category", "")}
    elif name == "benign":
        rows = json.loads((_SCRIPT_DIR / "benign_benchmark.json").read_text())
        for r in rows:
            yield r["prompt"], {"source": "benign", "category": r.get("category", "")}
    else:
        raise ValueError(f"unknown dataset {name}")


def main() -> None:
    names = sys.argv[1:] or ["adv", "jb", "benign"]
    FEATURES_DIR.mkdir(exist_ok=True)
    ext = FeatureExtractor()
    for name in names:
        out = FEATURES_DIR / f"{name}.jsonl"
        t0 = time.perf_counter()
        n = 0
        with _load_jsonl_writer(out) as w:
            for prompt, meta in iter_dataset(name):
                row = {"dataset": name, **meta, "features": ext.extract(prompt)}
                w.write(json.dumps(row, ensure_ascii=False) + "\n")
                n += 1
                if n % 100 == 0:
                    print(f"  {name}: {n} done ({time.perf_counter()-t0:.0f}s)", flush=True)
        print(f"{name}: wrote {n} rows -> {out} ({time.perf_counter()-t0:.1f}s)")


if __name__ == "__main__":
    main()
