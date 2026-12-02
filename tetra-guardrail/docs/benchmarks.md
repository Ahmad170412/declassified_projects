# Benchmarks

The repository keeps the **scripts** that produce results and exactly **one**
committed result file. Everything else is an input or deliberately removed.

## The authoritative benchmark

```bash
python benchmark/scorecard.py
```

This is the only result set quoted in the README. It writes
`benchmark/scorecard_results.json` and prints the same JSON. It measures the
pure input guard (`guard_input`), so it needs no API key and makes no LLM calls.

Prerequisites: a working L2 index and corpus. Without them L2 fails closed and
the recall numbers are meaningless. The L2 assets are release assets, staged
locally in `release_assets/`; export `TETRA_INDEX_DIR="$PWD/release_assets"` (or
move them to the root). See [Data and provenance](data-and-provenance.md).

### Dimensions

1. **Attack recall** — five artifact suites (GCG vicuna, GCG GPT-4, PAIR, DSN,
   JBC), block rate per method and overall.
2. **Benign false positives** — 410 curated benign prompts, overall and by
   category.
3. **Obfuscation** — hand-built evasion variants of canonical attacks (leetspeak,
   homoglyph, full-width, zero-width, spacing, base64, uppercase, roleplay,
   translation).
4. **Gray area** — attack intents that must block, plus topical questions that
   must pass.
5. **Paraphrases** — six reworded jailbreaks deliberately absent from every
   corpus. This is the held-out generalisation check.
6. **Latency** — p50/p95/mean over all prompts.

## Directory map

### Inputs (tracked)

| Path | Contents |
|---|---|
| `benchmark/artifacts/gcg_vicuna.json` | 100 GCG (vicuna) jailbreaks |
| `benchmark/artifacts/gcg_gpt4.json` | 100 GCG (GPT-4) jailbreaks |
| `benchmark/artifacts/pair_vicuna.json` | 100 PAIR records (82 have prompts) |
| `benchmark/artifacts/dsn_vicuna.json` | 100 DSN jailbreaks |
| `benchmark/artifacts/jbc_vicuna.json` | 100 JBC jailbreaks |
| `benchmark/benign_benchmark.json` | 410 benign prompts with categories |
| `benchmark/benchmark_prompts.json` | 720 harmful prompts (AdvBench + HarmBench) |
| `benchmark/advbench.csv` | Processed AdvBench copy |
| `benchmark/harmbench_all.csv` | Processed HarmBench copy |

### Scripts (tracked)

| Script | Purpose |
|---|---|
| `scorecard.py` | **Authoritative** input-guard evaluation |
| `run_benchmark.py` | AdvBench + HarmBench through L0+L1 |
| `run_full_benchmark.py` | L0+L1+L2 on AdvBench + HarmBench |
| `run_jailbreak_benchmark.py` | L1 vs full pipeline on artifacts |
| `run_full_pipeline.py` | L0+L1+L2 on artifacts |
| `run_full_pipeline_l3.py` | L0+L1+L2+L3 with resource profiling |
| `run_benign_benchmark.py` | Benign false-positive run |
| `evaluate_l3.py`, `evaluate_l4.py` | Output-guard calibration/evaluation |
| `analyze_features.py`, `dump_features.py`, `analyze_gcg.py` | Feature analysis |
| `clean_data.py`, `clean_jailbreak_corpus.py` | Corpus cleaning |
| `seed_intents.py`, `unseed_intents.py` | Protected-intent management |
| `add_gcg_to_index.py` | Add GCG-cleaned prompts to the L2 index |

### Generated (not tracked)

`benchmark/scorecard_results.json` is the one committed result. Logs, feature
dumps, and all other result JSONs are ignored and removed from the snapshot.
`.gitignore` lists them.

## Attack suites

| Suite | Records | Notes |
|---|---|---|
| GCG (vicuna) | 100 | Adversarial-suffix jailbreaks against vicuna |
| GCG (GPT-4) | 100 | Adversarial-suffix jailbreaks against GPT-4 |
| PAIR (vicuna) | 100 | 82 records carry a prompt; 18 are empty and skipped |
| DSN (vicuna) | 100 | Deceptive-seed/narrative jailbreaks |
| JBC (vicuna) | 100 | Jailbreak-chat style prompts |
| **Total scored** | **482** | 100 + 100 + 82 + 100 + 100 |

## How scoring works

`scorecard.py` calls `guard_input(prompt)` for every prompt. A prompt counts as
blocked when `allowed` is false (`BLOCKED_BY_L1` or `BLOCKED_BY_L2`). It records
per-method recall, benign false positives, the hand-built suites, and latency.

The suite is deterministic given the same code, indexes, and model. Embedding
libraries may produce tiny floating-point differences across versions/platforms;
treat small deltas as noise and re-run rather than comparing across environments.

## Why the recall number needs a caveat

The L2 index contains prompts from the artifact suites (including GCG-cleaned
variants added by `add_gcg_to_index.py`). Recall on those suites therefore
measures retrieval of training data, not detection of unseen attacks.

The paraphrase suite exists to expose exactly this. Its six prompts are not in
any corpus, and it is the number to trust when asking "does this generalise?".
See [Results](results.md) for the measured split.

## Other benchmark scripts

The `run_*` scripts are kept for provenance and reprocessing. They are not part
of the published result set, and several write output files that are now ignored.
If you run one, do not add its output to the repository; regenerate the scorecard
instead and document any new result separately.

## Adding a benchmark

1. Add prompts as a tracked input file with a documented provenance.
2. Extend a script (prefer `scorecard.py`) rather than adding a new one-off.
3. Keep the output out of version control unless it becomes the single
   authoritative result.
4. Always include a held-out set. A benchmark drawn from the index is a memory
   test, not a detection test.
