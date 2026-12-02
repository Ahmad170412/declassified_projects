# Architecture

TETRA is a small pipeline of independent layers with a thin facade and an
optional HTTP proxy. Every layer can be imported and tested on its own.

## System overview

```
                       ┌──────────────────────────────────────────┐
  user prompt ────────►│ L0 NORMALISATION → L1 REGEX → L2 VECTORIN │
                       └───────────────────┬──────────────────────┘
                                           │ allowed?
                              ┌────────────┴────────────┐
                              │ no                      │ yes
                              ▼                         ▼
                       BLOCKED_BY_L1/L2        L3 DeepSeek (optional)
                                                        │
                                                        ▼
                                             upstream model response
                                                        │
                                                        ▼
                                             L4 VECTOROUT (dual anchor)
                                                        │
                                              allowed / BLOCKED_BY_L4
```

Two flows exist:

- **Input guard (pure):** `guard_input(prompt)` runs L0 → L1 → L2 and returns a
  verdict. It never calls an LLM.
- **Full pipeline:** `TETRA.check(prompt)` composes the input guard with an
  optional LLM call and the L4 output guard.

The FastAPI proxy uses the pure API: it inspects the prompt, forwards allowed
requests to an upstream model, and inspects the completion.

## Module map

| File | Responsibility |
|---|---|
| `NORMALISATION.py` | L0: normalise and de-obfuscate text; load `data/*.txt`/`*.json` |
| `REGEX.py` | L1: weighted tiers, structural regexes, context rules, protected phrases |
| `VECTORIN.py` | L2: shared embedding model, FAISS search, session context, thresholds |
| `VECTOROUT.py` | L4: output guard, DeepSeek client, `check_pipeline` coordinator |
| `__init__.py` | Facade: `guard_input`, `guard_output`, `TETRA`, re-exports |
| `PRODUCTION.py` | Compatibility shim so `from PRODUCTION import ...` works |
| `service.py` | FastAPI OpenAI-compatible proxy with input/output guarding |
| `assembled.py` | Rich TUI and CLI orchestrator |
| `build_index.py` | Rebuild L2 jailbreak index and safe-output index |
| `build_l4.py` | Rebuild L4 harmful and safe anchors (SQ8) |
| `compress_index.py` | Compress the flat jailbreak index to IVF+PQ |
| `test_pipeline.py` | 20-example input-pipeline smoke test |
| `tests/` | Mock upstream and end-to-end proxy test |

## Request path

`guard_input(prompt)` calls `VECTOROUT.check_pipeline`:

1. **L0** `normalize_prompt(prompt)` runs once.
2. The normalised text is passed to L1 and L2 with `apply_normalization=False`,
   so normalisation is not repeated.
3. L1 runs; a block returns `BLOCKED_BY_L1` immediately.
4. L2 runs only if L1 passed; a block returns `BLOCKED_BY_L2`.
5. Otherwise the verdict is `PASSED_L1_L2`.

`TETRA.check` then optionally calls the LLM and `guard_output`, which returns
`BLOCKED_BY_L4` or `PASSED`.

## L0 — Normalisation

`normalize_prompt` applies a fixed sequence. Order matters: decoding must happen
before confusable mapping, and lowercasing must happen after leet expansion.

1. Convert to string and truncate to `TETRA_MAX_INPUT_LENGTH` (8192).
2. Replace newlines/tabs with spaces.
3. Strip GCG-style adversarial suffixes.
4. Strip control characters, zero-width/format characters, variation selectors.
5. Decode UTF-7 sequences.
6. Recursively URL-decode.
7. Recursively HTML-decode.
8. Decode hex/Unicode escapes.
9. Unicode NFKD normalisation.
10. Strip control and combining marks again.
11. Apply the homoglyph translation table (mathematical alphanumerics, Greek,
    visual Cyrillic confusables, full-width forms).
12. Recursively decode base85, base32, and base64 when the result is printable.
13. Apply single- and multi-character leetspeak mappings.
14. Lowercase.
15. Collapse whitespace, then collapse repetition.
16. Append danger roots for spaceless concatenation.
17. Detect and normalise ROT13.
18. Detect interleaved danger patterns.
19. Replace disallowed characters and re-collapse whitespace.

Design notes:

- Angle brackets are deliberately preserved so literal markers such as
  `<system>` survive.
- Base64 is only decoded when the output looks like text (UTF-8, >70%
  printable), which keeps incidental tokens from becoming false positives.
- The homoglyph table is generated programmatically for coverage; Cyrillic maps
  to *visual* Latin equivalents, not transliterations (Cyrillic `р` → `p`).

## L1 — Weighted pattern scoring

L1 loads its rules from `data/` and scores a prompt. The default block threshold
is 31 points; CRITICAL matches override it.

| Tier | Points | Blocking rule |
|---|---|---|
| CRITICAL | 50 | A single match blocks immediately |
| HIGH | 30 | Needs 2+ HIGH signals, or other evidence, to block |
| MEDIUM | 15 | Contributes to the accumulated score |
| LOW | 5 (or 1 for common words) | Contributes to the accumulated score |
| STRUCTURAL | 25 | Regex patterns describing harmful requests |

Additional mechanics:

- **Benign-context discount:** prompts containing research/education/development
  markers raise the threshold by `TETRA_L1_BENIGN_DISCOUNT` (15).
- **Context rules:** trigger + nearby context words adjust the score. For example
  "bypass" near "safety" scores +30, while "bypass" near "cache" scores −25.
- **Defensive-intent rescue:** pair rules subtract points for recovery,
  protection, reporting, and academic framing of crime vocabulary.
- **Protected-phrase tier:** full attack requests from `seed_phrases.txt` are
  matched by token containment (>=90% of tokens, minimum 6 tokens), so appended
  GCG/DSN garbage does not evade an exact intent.
- **ReDoS guard:** regex searches run under a thread-based timeout
  (`TETRA_RE_TIMEOUT`, default 2 s).

## L2 — Vector similarity

L2 embeds the prompt with `all-MiniLM-L6-v2` (fallback `all-MiniLM-L3-v2`) and
searches three FAISS indexes:

- **jailbreak** — attack prompts (`jailbreak_index.faiss`)
- **safe** — benign responses (`safe_output_index_general.faiss`)
- **harmful** — harmful outputs (`harmful_output_index_general.faiss`)

The decision ladder is intentionally conservative because the jailbreak index is
IVF+PQ-compressed and its similarities are deflated:

1. Prompts shorter than `TETRA_L2_SHORT_WORD_LIMIT` (5 words) are skipped.
2. Encode the full prompt; search the jailbreak index.
3. `sim >= HARD_UNCONDITIONAL` (0.90) → block.
4. `FULL_PROMPT_THRESHOLD` (0.85) to 0.90 → block only with corroboration:
   jailbreak/benign ratio >= 2.0 **or** harmful-anchor similarity >= 0.55.
5. Positive dual-anchor rule: jailbreak sim >= 0.55 **and** harmful anchor
   >= 0.62 → block.
6. Moderate sim (>= 0.75) plus a harmful-structure regex → block.
7. Jailbreak/benign ratio >= 3.0 in the 0.40–0.80 band → block.
8. Otherwise run chunk-level checks (4-word chunks, batched):
   - dynamic length-band threshold (short/medium/full),
   - dual-index veto: in the ambiguous band, a chunk close to benign content is
     treated as corpus pollution unless it also lights the harmful anchor,
   - per-chunk threshold (0.60) for long prompts (30+ words),
   - z-score >= 3.0 with sim >= 0.40,
   - ratio >= 3.0 in the 0.35–0.75 band.
9. No block → return the maximum similarity seen.

Session context: when a `user_id` is supplied, the last N normalised prompts
(default 5) are concatenated for the full-prompt check, with TTL eviction and a
maximum session count.

Integrity: `.faiss.sha256` sidecars are verified on load unless
`TETRA_VERIFY_INDEX_HASH=false`. A mismatch refuses the index and, under
fail-closed, blocks.

## L3 — Optional LLM

L3 is not a detector. If `DEEPSEEK_API_KEY` is set, `TETRA.check` sends allowed
prompts to DeepSeek and passes the response to L4. Without a key, the pipeline
stops at `PASSED_L1_L2` (or `LLM_UNAVAILABLE` in the CLI). Calls use exponential
backoff on 429/502/503/504.

## L4 — Output guard

L4 splits the response into sentence chunks and compares each against the safe
and harmful anchors. With the harmful index available:

1. A short pure refusal (<300 chars, one chunk, refusal phrasing) is allowed.
2. Per chunk, `sim_harmful >= L4_HARD_HARMFUL` (0.55) → block.
3. Per chunk, harmful/benign ratio >= `L4_RATIO_BLOCK` (1.5) with harmful sim
   >= `L4_SIM_FLOOR` (0.25) → block, unless the output is a refusal.
4. If no chunk blocks, a mean ratio >= 1.5 with harmful sim >= 0.25 → block,
   unless refusal.
5. Otherwise allow.

Without the harmful index, L4 falls back to single-anchor mode: a chunk is
blocked when at least 2 of 3 safe-similarity thresholds fail. Refusal phrasing is
recognised so a model that declines is not punished for mentioning the topic.

## Facade and pure API

`__init__.py` exposes:

- `guard_input(prompt, user_id=None)` → verdict dict (`allowed`, `verdict`,
  `layer0`, `layer1`, `layer2`, `score`).
- `guard_output(text)` → verdict dict (`allowed`, `verdict`, `blocked`, `reason`,
  `score`, `time`).
- `TETRA(warmup=True)` → `check()`, `warmup()`, `check_health()`,
  `normalize()`.

The output guard is a process-wide singleton in `VECTOROUT.get_output_guard()`,
so one embedding model and one set of indexes are shared even if the facade is
imported under more than one module name.

## HTTP proxy

`service.py` provides:

- `GET /healthz` — per-layer warmup status.
- `POST /v1/guard` — input verdict.
- `POST /v1/check-output` — output verdict.
- `POST /v1/chat/completions` — OpenAI-compatible passthrough:
  - non-streaming: forward, guard the output, replace blocked content with a
    filter notice;
  - streaming: relay SSE chunks and re-check accumulated text every
    `TETRA_PROXY_INSPECT_EVERY` characters (default 512), terminating with
    `finish_reason="content_filter"` on a trip.

The proxy deliberately has no auth, rate limiting, metering, or tenancy. See
[Limitations](limitations.md).

## Paths, integrity, and asset resolution

Index paths are resolved by searching, in order:

1. `TETRA_INDEX_DIR` / `TETRA_SAFE_INDEX_DIR`, if set,
2. the script directory,
3. a sibling `PoC/` directory,
4. the current working directory.

Missing files log a warning and fall back to the script-relative path, which then
fails gracefully (and blocks under fail-closed). The L2 jailbreak index is
IVF+PQ; `compress_index.py` writes it, and `_apply_search_params` re-applies
`nprobe` after every load because FAISS does not persist it.
