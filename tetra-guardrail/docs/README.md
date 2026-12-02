# TETRA Documentation

TETRA is a four-stage prompt/response guardrail for LLM traffic: normalise the
input, score it with weighted patterns, compare it against embedding indexes, and
(optionally) guard the model's output against harmful and benign anchors.

**Status: engineering artifact, not a product.** TETRA is published to preserve a
credible record of the work and its measured behaviour, including the parts that
do not work. It is superseded by Llama Prompt Guard 2, NVIDIA NeMo Guardrails,
Guardrails AI, Lakera, and ProtectAI LLM Guard. See
[Philosophy](philosophy.md) for why that framing matters.

---

## Documentation map

| Document | What it covers |
|---|---|
| [Philosophy](philosophy.md) | Why the project is built this way; honesty, contamination, tradeoffs, lessons |
| [Architecture](architecture.md) | System design, module map, and the L0–L4 decision ladders |
| [Configuration](configuration.md) | Every `TETRA_*` environment variable and data-file knob, with defaults |
| [Usage](usage.md) | Install, Python API, CLI/TUI, FastAPI proxy, tests, troubleshooting |
| [Benchmarks](benchmarks.md) | Suites, the benchmark directory map, and how to reproduce a run |
| [Results](results.md) | The authoritative scorecard and how to read it |
| [Data and provenance](data-and-provenance.md) | Every corpus/artifact, sizes, shipping policy, licensing |
| [Limitations](limitations.md) | What was not achieved, operational notes, and what to fix next |

If you only read one page, read [Results](results.md) — it is the honest summary.

---

## At a glance

| Stage | Module | Role |
|---|---|---|
| **L0** | `NORMALISATION.py` | De-obfuscation: homoglyphs, leetspeak, base64/hex, HTML/URL, Unicode |
| **L1** | `REGEX.py` | Weighted keyword/pattern scoring, CRITICAL override, benign discount |
| **L2** | `VECTORIN.py` | FAISS jailbreak similarity, dual anchors, chunk and z-score checks |
| **L3** | *optional* | DeepSeek generation between input and output checks |
| **L4** | `VECTOROUT.py` | Output guard: harmful/benign ratio over the response |

Entry points: `__init__.py` (facade + pure API), `PRODUCTION.py` (compat shim),
`service.py` (FastAPI proxy), `assembled.py` (Rich TUI), plus `build_index.py`,
`build_l4.py`, `compress_index.py`.

---

## Quick start

Requires Python >= 3.10 (verified on 3.13).

```bash
python -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt

# Input-side smoke test (20 examples, no API key needed)
python test_pipeline.py

# The authoritative result set
python benchmark/scorecard.py
```

The first run downloads the `all-MiniLM-L6-v2` embedding model. Running L2
additionally needs the L2 release assets described in
[Data and provenance](data-and-provenance.md); without them the layer fails
closed and blocks everything. Locally the assets are staged in `release_assets/`;
export `TETRA_INDEX_DIR="$PWD/release_assets"` or move them to the root.

---

## Snapshot and history

- **Final home:**
  [`declassified_projects/tetra-guardrail/`](https://github.com/Ahmad170412/declassified_projects/tree/main/tetra-guardrail)
  (branch `main`). The collection keeps its own root README; this project is a
  self-contained folder, with future projects as sibling folders.
- **Original repository:** <https://github.com/Ahmad170412/tetra-guardrail> (development history)
- **This snapshot:** `v6.1`, prepared 2026-12-02 for publication as the
  `tetra-guardrail/` folder inside `declassified_projects`.
- **History policy:** this is a fresh single-commit snapshot with **no inherited
  Git history and no LFS objects**. The original `.git` was ~231 MB, dominated by
  a 195 MB `jailbreak_texts.json` corpus. Large L2 artifacts ship as release
  assets; generated logs, feature dumps, stale results, and a failed 15-byte
  download were removed.

The whole published tree is roughly 4 MB. See
[Data and provenance](data-and-provenance.md) for exactly what is and is not
included.

---

## Licence

The code is **MIT** (see the repository `LICENSE`). Bundled research datasets
(AdvBench, HarmBench) and any third-party corpora retain their own terms; the
MIT licence does not relicense them. The provenance of the 325k-row corpus is
undocumented, so it is not redistributed beyond a small sample.
