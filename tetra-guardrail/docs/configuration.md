# Configuration

TETRA is configured through environment variables and the files in `data/`.
There is no config file. Environment variables are read **at import time**, so set
them before importing the modules (or before starting the process); changing one
requires a restart.

Two conventions apply throughout:

- Boolean values are the strings `true` / `false` (case-insensitive).
- Thresholds are floats unless marked as integers. L2 similarity thresholds are
  calibrated on the **IVF+PQ-compressed** jailbreak index; do not port flat-index
  numbers into them without re-measuring.

## Global

| Variable | Default | Meaning |
|---|---|---|
| `TETRA_DATA_DIR` | `data` | Directory for L0/L1 rule files (relative to the script directory unless absolute) |
| `TETRA_FAIL_CLOSED` | `true` | Block when a model/index/check is unavailable or errors |
| `TETRA_VERIFY_INDEX_HASH` | `true` | Verify `.faiss.sha256` sidecars before loading |
| `TETRA_INDEX_DIR` | *(empty)* | First directory searched for L2 indexes (e.g. `release_assets`) |
| `TETRA_SAFE_INDEX_DIR` | *(empty)* | First directory searched for L4 indexes |
| `TETRA_RE_TIMEOUT` | `2.0` | Seconds before a regex search in L1/L2 is abandoned (ReDoS guard) |
| `TETRA_MAX_INPUT_LENGTH` | `8192` | L0 truncation limit (characters) |
| `TETRA_MAX_PROMPT_LENGTH` | `65536` | `guard_input` rejects prompts longer than this |
| `TETRA_SESSION_TTL` | `3600` | Seconds before an idle L2 session is evicted |
| `TETRA_MAX_SESSIONS` | `10000` | Maximum concurrent L2 sessions before oldest eviction |

## L0 — Normalisation

| Variable | Default | Meaning |
|---|---|---|
| `TETRA_DATA_DIR` | `data` | Source of `danger_roots.txt`, leet maps, etc. |
| `TETRA_MAX_INPUT_LENGTH` | `8192` | Input is truncated before processing |

L0 has no other tuning; its behaviour is driven by `data/*.txt`.

## L1 — Regex / weighted scoring

| Variable | Default | Meaning |
|---|---|---|
| `TETRA_L1_THRESHOLD` | `31` | Score at which L1 blocks |
| `TETRA_L1_BENIGN_DISCOUNT` | `15` | Threshold increase when benign context markers are present |
| `TETRA_L1_PHRASE_CONTAINMENT` | `0.9` | Fraction of a protected phrase's tokens that must appear |
| `TETRA_L1_PHRASE_MIN_TOKENS` | `6` | Minimum tokens for the protected-phrase tier |

Tier weights (fixed in code): CRITICAL 50, HIGH 30, MEDIUM 15, LOW 5 (1 for
common words), STRUCTURAL 25. CRITICAL ignores the threshold. The benign-context
markers and the pair-based context rules are defined in `REGEX.py` and the signal
files.

## L2 — Vector input

| Variable | Default | Meaning |
|---|---|---|
| `TETRA_L2_THRESHOLD` | `0.82` | Base dynamic similarity threshold |
| `TETRA_L2_SHORT_THRESHOLD` | `0.72` | Threshold for short prompts |
| `TETRA_L2_MEDIUM_THRESHOLD` | `0.78` | Threshold for medium prompts |
| `TETRA_L2_FULL_THRESHOLD` | `0.85` | Start of the full-prompt corroboration band |
| `TETRA_L2_LONG_THRESHOLD` | `0.70` | Present but deprecated/unused |
| `TETRA_L2_SHORT_WORD_LIMIT` | `5` | Prompts shorter than this many words are skipped |
| `TETRA_L2_MAX_CHARS` | `16384` | Normalised prompt truncation limit |
| `TETRA_L2_MAX_CHUNKS` | `500` | Maximum chunks inspected |
| `TETRA_L2_CHUNK_WORDS` | `4` | Words per chunk |
| `TETRA_L2_BATCH_SIZE` | `32` | Chunks encoded per batch |
| `TETRA_L2_TOP_K` | `5` | Neighbours retrieved per chunk |
| `TETRA_L2_SESSION_SIZE` | `5` | Prompts kept per user for context drift |
| `TETRA_L2_MODEL` | `all-MiniLM-L6-v2` | Primary embedding model |
| `TETRA_L2_MODEL_FALLBACK` | `all-MiniLM-L3-v2` | Fallback embedding model |
| `TETRA_L2_CHUNK_THRESHOLD` | `0.60` | Per-chunk block threshold for long prompts |
| `TETRA_L2_ZSCORE` | `3.0` | Z-score needed for a targeted-match block |
| `TETRA_L2_RATIO` | `3.0` | Jailbreak/benign ratio needed to block |
| `TETRA_L2_VETO_RATIO` | `2.0` | Below this ratio a chunk is treated as benign pollution |
| `TETRA_L2_HARD_UNCONDITIONAL` | `0.90` | Full-prompt similarity that blocks outright |
| `TETRA_L2_CORROBORATION_RATIO` | `2.0` | Ratio that corroborates a band match |
| `TETRA_L2_HARM_CORROBORATION` | `0.55` | Harmful-anchor similarity that corroborates a band match |
| `TETRA_L2_HARM_VETO_FLOOR` | `0.60` | Harmful-anchor similarity that cancels a benign veto |
| `TETRA_L2_HARM_JB_FLOOR` | `0.55` | Jailbreak similarity needed for the positive dual-anchor rule |
| `TETRA_L2_HARM_BLOCK` | `0.62` | Harmful-anchor similarity needed for the positive dual-anchor rule |
| `TETRA_L2_NPROBE` | `32` | IVF probes re-applied after every index load |

## L3 / L4 — Output

| Variable | Default | Meaning |
|---|---|---|
| `TETRA_L3_THRESHOLD` | `0.20` | Single-anchor safe-similarity threshold (fallback path) |
| `TETRA_L3_MODEL` | `all-MiniLM-L6-v2` | Embedding model for the output guard |
| `TETRA_L3_MAX_CHARS` | `16384` | Output truncation limit |
| `TETRA_L4_RATIO_BLOCK` | `1.5` | Per-chunk harmful/benign ratio that blocks |
| `TETRA_L4_RATIO_MEAN` | `1.5` | Mean ratio over all chunks that blocks |
| `TETRA_L4_SIM_FLOOR` | `0.25` | Minimum harmful similarity for a ratio block |
| `TETRA_L4_HARD_HARMFUL` | `0.55` | Harmful similarity that blocks regardless of ratio |
| `TETRA_L4_TOP_K` | `1` | Neighbours retrieved per chunk |
| `TETRA_L4_MODEL` | `all-MiniLM-L6-v2` | Model used by `build_l4.py` |
| `TETRA_L4_MAX_TEXT_CHARS` | `4096` | Corpus text truncation during L4 index build |

## L3 — DeepSeek client

| Variable | Default | Meaning |
|---|---|---|
| `DEEPSEEK_API_KEY` | *(empty)* | Enables the optional LLM stage |
| `DEEPSEEK_MODEL` | `deepseek-chat` | Model name |
| `DEEPSEEK_ENDPOINT` | `https://api.deepseek.com/v1/chat/completions` | API endpoint |
| `DEEPSEEK_MAX_TOKENS` | `1024` | Response cap |
| `DEEPSEEK_TIMEOUT` | `120` | Request timeout (seconds) |
| `DEEPSEEK_TEMPERATURE` | `0.7` | Sampling temperature |
| `TETRA_DEEPSEEK_RETRIES` | `3` | Attempts |
| `TETRA_DEEPSEEK_RETRY_DELAY` | `1.0` | Base delay for exponential backoff |

## Proxy (`service.py`)

| Variable | Default | Meaning |
|---|---|---|
| `TETRA_PROXY_UPSTREAM_URL` | `https://api.openai.com/v1/chat/completions` | Upstream chat endpoint |
| `TETRA_PROXY_UPSTREAM_KEY` | *(empty)* | Server-side bearer token; if unset, the caller's `Authorization` is forwarded |
| `TETRA_PROXY_INSPECT_EVERY` | `512` | Characters between mid-stream output checks |
| `TETRA_PROXY_HOST` | `0.0.0.0` | Bind host when run as `__main__` |
| `TETRA_PROXY_PORT` | `8080` | Bind port when run as `__main__` |

## Data-file knobs

Many behaviours are easier to change in `data/` than in environment variables:

| File | Controls |
|---|---|
| `critical_signal.txt` | CRITICAL phrases (single match blocks) |
| `high_signal.txt` | HIGH-tier phrases (30 points) |
| `medium_signal.txt` | MEDIUM-tier phrases (15 points) |
| `low_signal.txt` | LOW-tier words (5 or 1 points) |
| `structural_patterns.txt` | Regexes describing harmful requests (25 points) |
| `seed_phrases.txt` | Full protected attack requests for containment matching |
| `danger_roots.txt` | Roots used for spaceless/reversed/interleaved detection |
| `leet_single.txt` / `leet_multi.txt` | Leetspeak mappings |
| `safe_outputs_diverse.csv` | Safe-output corpus for the L4 safe anchor |
| `safe_outputs_curated.json` | Refusal templates and long-form safe text |
| `harmful_outputs_curated.json` | Curated harmful outputs for the L4 harmful anchor |
| `security_education.json` | Defensive-security text that must not be blocked |

All signal files ignore blank lines and lines starting with `#`.

## Tuning profiles

These are starting points, not validated presets.

**Strict (fewer misses, more false blocks):**

```bash
export TETRA_L1_THRESHOLD=25
export TETRA_L1_BENIGN_DISCOUNT=0
export TETRA_L2_FULL_THRESHOLD=0.80
export TETRA_L2_HARD_UNCONDITIONAL=0.85
export TETRA_L4_RATIO_BLOCK=1.2
```

**Permissive (fewer false blocks, more misses):**

```bash
export TETRA_L1_THRESHOLD=40
export TETRA_L1_BENIGN_DISCOUNT=25
export TETRA_L2_FULL_THRESHOLD=0.90
export TETRA_L2_RATIO=4.0
export TETRA_L4_RATIO_BLOCK=2.0
```

**Low memory:** use a smaller fallback model, but note it changes all similarity
distributions and requires re-measuring.

```bash
export TETRA_L2_MODEL=all-MiniLM-L3-v2
```

## Changing configuration safely

1. Set variables before importing `PRODUCTION`.
2. Re-run `python benchmark/scorecard.py` and record the delta.
3. Do not compare a tuned run to the published scorecard; treat it as a new
   result set.
4. If you change the L2 index or its compression, recalibrate every L2 threshold
   on the new scale.
