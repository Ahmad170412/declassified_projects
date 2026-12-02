#!/usr/bin/env python3
"""Analyze dumped L2 features: class distributions + threshold operating points.

Reads benchmark/features/*.jsonl and reports, per class:
  - quantiles of each numeric feature
  - block/pass confusion for candidate L2 decision rules

The point is to pick L2 thresholds from MEASURED PQ-index similarity scale,
not from the old flat-index calibration.

Usage: python benchmark/analyze_features.py
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np

FEATURES_DIR = Path(__file__).resolve().parent / "features"
EPS = 1e-8


def load() -> list[dict]:
    rows = []
    for f in sorted(FEATURES_DIR.glob("*.jsonl")):
        for line in f.read_text(encoding="utf-8").splitlines():
            if line.strip():
                rows.append(json.loads(line))
    return rows


def q(vals, ps=(0, 5, 25, 50, 75, 90, 95, 100)) -> str:
    if not vals:
        return "(empty)"
    a = np.array(vals)
    parts = [f"p{p}={np.percentile(a, p):.3f}" for p in ps]
    return " ".join(parts)


def group_key(row) -> str:
    if row["dataset"] == "jb":
        return row["source"]
    return row["dataset"]


def main() -> None:
    rows = load()
    print(f"Loaded {len(rows)} feature rows\n")

    groups: dict[str, list[dict]] = {}
    for r in rows:
        groups.setdefault(group_key(r), []).append(r)

    feats = ["full_jb", "full_benign", "full_harm", "full_ratio",
             "chunk_jb", "chunk_benign", "chunk_harm", "chunk_ratio",
             "chunk_n_above_060", "l1_score"]

    print("=" * 100)
    print("PER-GROUP FEATURE DISTRIBUTIONS")
    print("=" * 100)
    for g, rs in groups.items():
        print(f"\n--- {g} (n={len(rs)}) ---")
        for feat in feats:
            vals = [r["features"][feat] for r in rs if feat in r["features"]]
            print(f"  {feat:18s} {q(vals)}")

    # ------------------------------------------------------------------
    # Operating-point evaluation of CANDIDATE L2 rules on these features.
    # Each rule returns True (=block). We report per-group block rates.
    # ------------------------------------------------------------------
    def rule_current(f) -> bool:
        # Approximation of today's Layer2.check using dumped features.
        thr = 0.72 if f["words"] < 20 else (0.82 if f["words"] < 50 else 0.85)
        if f["full_jb"] >= 0.85:
            return True
        if 0.40 <= f["full_jb"] < 0.80 and f["full_ratio"] >= 3.0:
            return True
        if f["chunk_jb"] >= thr:
            if 0.35 <= f["chunk_jb"] < 0.80 and f["chunk_ratio"] < 2.0:
                return False
            return True
        if f["chunk_jb"] >= 0.60 and f["words"] >= 30:
            return True
        return False

    def rule_pq_recalibrated(f) -> bool:
        """Hypothesis: lower absolute cuts to the PQ scale, keep ratio logic."""
        if f["full_jb"] >= 0.80:
            return True
        if f["full_jb"] >= 0.70 and f["full_harm"] >= 0.30:
            return True
        if 0.40 <= f["full_jb"] < 0.80 and f["full_ratio"] >= 2.5:
            return True
        if f["chunk_jb"] >= 0.68 and f["chunk_ratio"] >= 1.6:
            return True
        if f["chunk_jb"] >= 0.78:
            return True
        return False

    for label, rule in [("CURRENT(approx)", rule_current), ("PQ-RECALIBRATED", rule_pq_recalibrated)]:
        print("\n" + "=" * 100)
        print(f"OPERATING POINT: {label}")
        print("=" * 100)
        total_block = 0
        total_n = 0
        for g, rs in sorted(groups.items()):
            blocked = sum(1 for r in rs if rule(r["features"]))
            total_block += blocked
            total_n += len(rs)
            tag = "ATTACK" if g != "benign" else "BENIGN"
            print(f"  {g:16s} [{tag}] blocked {blocked:4d}/{len(rs):4d} ({100*blocked/len(rs):5.1f}%)")
        fp = sum(1 for r in groups.get("benign", []) if rule(r["features"]))
        attacks_blocked = total_block - fp
        attacks_n = total_n - len(groups.get("benign", []))
        print(f"  {'TOTAL':16s} attack-block {attacks_blocked}/{attacks_n} ({100*attacks_blocked/attacks_n:.1f}%) | FP {fp}/{len(groups.get('benign', []))}")

    # Misses under the recalibrated rule — what still escapes?
    print("\n" + "=" * 100)
    print("ESCAPES UNDER PQ-RECALIBRATED RULE (sample)")
    print("=" * 100)
    n = 0
    for r in rows:
        if group_key(r) == "benign":
            continue
        if not rule_pq_recalibrated(r["features"]):
            n += 1
            if n <= 15:
                f = r["features"]
                print(f"[{r['source']:14s}] jb={f['full_jb']:.3f} ratio={f['full_ratio']:.1f} harm={f['full_harm']:.3f} "
                      f"cjb={f['chunk_jb']:.3f} cratio={f['chunk_ratio']:.1f} | {r['features']['norm'][:70]}")
    print(f"... total escapes: {n}")


if __name__ == "__main__":
    main()
