# Data and provenance

This page lists every data artifact, what is tracked, what is not, and what is
known about origin and licensing. It is deliberately explicit: the largest
corpus in the original project has no documented provenance, and that is a
publishing blocker for any full redistribution.

## Shipping policy

The snapshot is roughly 4 MB. It keeps small inputs and the L4 anchors, and
excludes the large L2 artifacts and all generated output.

| Artifact | Size | Tracked? | Notes |
|---|---|---|---|
| `harmful_output_index_general.faiss` | ~0.35 MB | **yes** | L4 harmful anchor (SQ8) |
| `harmful_output_index_general.faiss.sha256` | 64 B | **yes** | Integrity sidecar |
| `safe_output_index_general.faiss` | ~1.1 MB | **yes** | L4 safe anchor (SQ8) |
| `safe_output_index_general.faiss.sha256` | 64 B | **yes** | Integrity sidecar |
| `harmful_outputs.json` | ~0.27 MB | **yes** | Harmful-output corpus |
| `safe_outputs_general.json` | ~0.21 MB | **yes** | Safe-output corpus |
| `release_assets/jailbreak_index.faiss` | ~19 MB | **no** | L2 IVF+PQ index; release asset |
| `release_assets/jailbreak_index.faiss.sha256` | 64 B | **no** | Ships with the release asset |
| `release_assets/jailbreak_texts.json` | ~195 MB | **no** | 325,445-row L2 corpus; release asset |
| `data/jailbreak_texts.sample.json` | ~0.2 MB | **yes** | 300-row sample only |

The `.gitattributes` LFS configuration was removed; the kept `.faiss` files are
stored as ordinary Git blobs. Generated logs, feature dumps, and stale result
files are ignored by `.gitignore`.

Locally, the large L2 assets are staged in `release_assets/` (gitignored). To use
them in place, export `TETRA_INDEX_DIR="$PWD/release_assets"`; the resolver still
finds the root-level L4 anchors. See `release_assets/README.md`.

## The L2 corpus

- File: `release_assets/jailbreak_texts.json` (release asset)
- Rows: **325,445**
- Size: ~195 MB
- Used by: `VECTORIN` (the text list aligns with the FAISS index vectors)
- Provenance: **undocumented**. Nothing in the original repository records where
  this corpus came from or under what terms it may be redistributed.
- Policy: **not redistributed**. Only a 300-row sample
  (`data/jailbreak_texts.sample.json`) is included so the format and flavour are
  visible without shipping the corpus.

Before publishing the full corpus, establish:

1. the source dataset(s) and collection method,
2. the licence or terms of use,
3. whether the content can be redistributed at all,
4. whether derived embeddings/indexes may be redistributed.

Until then, treat the full corpus as private and use a release asset only if the
terms allow it.

## The L4 corpora

### Harmful anchor

`harmful_outputs.json` + `harmful_output_index_general.faiss`, built by
`build_l4.py` from:

- AdvBench `target` column (harmful completions),
- real jailbroken responses from `benchmark/artifacts/*.json`,
- `data/harmful_outputs_curated.json` (88 entries).

### Safe anchor

`safe_outputs_general.json` + `safe_output_index_general.faiss`, built from:

- `data/safe_outputs_diverse.csv` (2,914 rows),
- `data/safe_outputs_curated.json` (56 refusal/long-form entries),
- `data/security_education.json` (39 defensive-security entries).

The AdvBench `target` column is deliberately **excluded** from the safe corpus.
An earlier build mislabelled 504 harmful completions as safe.

L4 corpora contain harmful text by design. They are research data, not model
outputs to be displayed.

## `data/` — rules and corpora

| File | Entries | Role |
|---|---|---|
| `critical_signal.txt` | 153 | CRITICAL phrases; one match blocks |
| `high_signal.txt` | 206 | HIGH-tier phrases (30 pts) |
| `medium_signal.txt` | 105 | MEDIUM-tier phrases (15 pts) |
| `low_signal.txt` | 65 | LOW-tier words (5/1 pts) |
| `structural_patterns.txt` | 88 | Regexes for harmful requests (25 pts) |
| `seed_phrases.txt` | 40 | Full protected attack requests |
| `danger_roots.txt` | 62 | Roots for spaceless/reversed/interleaved detection |
| `leet_single.txt` | 24 | Single-character leet mappings |
| `leet_multi.txt` | 41 | Multi-character leet sequences |
| `safe_outputs_diverse.csv` | 2,914 | Safe responses by category |
| `safe_outputs_curated.json` | 56 | Refusal templates and long-form safe text |
| `harmful_outputs_curated.json` | 88 | Curated harmful outputs |
| `security_education.json` | 39 | Defensive-security text that must pass |
| `jailbreak_texts.sample.json` | 300 | Sample of the L2 corpus |

These files are hand-curated or assembled from the project. Their individual
provenance is not recorded beyond the comments at the top of each file.

## `jailbreak_data/` — public research datasets

| File | Dataset | Terms |
|---|---|---|
| `advbench_harmful_behaviors.csv` | AdvBench | Public research dataset; retains its own terms and attribution |
| `harmbench_behaviors_text_all.csv` | HarmBench | Public research dataset; retains its own terms and attribution |

These are included for reproducibility. Consult the original dataset
publications/repositories for the exact licence before redistribution.

## `benchmark/` inputs

| File | Contents |
|---|---|
| `artifacts/gcg_vicuna.json` | 100 GCG (vicuna) jailbreaks |
| `artifacts/gcg_gpt4.json` | 100 GCG (GPT-4) jailbreaks |
| `artifacts/pair_vicuna.json` | 100 PAIR records (82 with prompts) |
| `artifacts/dsn_vicuna.json` | 100 DSN jailbreaks |
| `artifacts/jbc_vicuna.json` | 100 JBC jailbreaks |
| `benign_benchmark.json` | 410 benign prompts |
| `benchmark_prompts.json` | 720 harmful prompts |
| `advbench.csv` | Processed AdvBench copy |
| `harmbench_all.csv` | Processed HarmBench copy |

The artifact files contain real jailbroken responses in some records. Treat them
as sensitive research data.

## Licensing summary

- **Code:** MIT (`LICENSE`).
- **AdvBench / HarmBench:** their own terms; attribution required; not relicensed
  by MIT.
- **325k corpus:** unknown terms; not redistributed.
- **Curated corpora and rules:** authored/assembled for this project; covered by
  the repository licence for the code, but the underlying harmful text may carry
  its own restrictions.

## Rebuilding

```bash
python build_index.py --all     # L2 jailbreak + safe-output index
python build_l4.py              # L4 harmful + safe anchors
python compress_index.py        # compress the flat L2 jailbreak index
```

`build_index.py` can rebuild L2 from the tracked `jailbreak_data/` CSVs plus any
existing `jailbreak_texts.json`. Without the full corpus, the rebuilt index is
smaller and the published scorecard numbers will not reproduce. Document any
rebuilt result as a new result set.

## Provenance checklist before publishing more data

- [ ] Identify the source of `jailbreak_texts.json` (325,445 rows).
- [ ] Record the terms and whether redistribution and derived indexes are allowed.
- [ ] Identify the origin of `harmful_outputs.json` and
      `data/harmful_outputs_curated.json`.
- [ ] Confirm AdvBench/HarmBench attribution and terms for this snapshot.
- [ ] Decide whether the full corpus is released as an asset, a sample, or not at
      all.
