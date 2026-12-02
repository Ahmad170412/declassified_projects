# Limitations

TETRA is published as an engineering artifact. This page lists what it does not
do, so the record is not mistaken for a production guardrail.

## Detection quality

| Limitation | Evidence |
|---|---|
| Poor generalisation to unseen phrasing | 1/6 paraphrases caught |
| Incomplete obfuscation coverage | 9/12 variants; mild leetspeak, French translation, and one homoglyph variant pass |
| Non-trivial false-positive rate | 16/410 benign prompts blocked (3.9%) |
| Defensive-security vocabulary is hazardous | Ransomware recovery, phishing reporting, exploit coursework appear in the false-positive set |
| Benchmark recall is contaminated | The L2 index contains the artifact prompts; 100% recall is memorisation |
| Translation attacks pass | Only English-normalising rules exist; no multilingual detection |
| No semantic intent model beyond embeddings | Paraphrases that avoid both signal words and near neighbours pass |

The held-out paraphrase suite is the honest summary: **1 of 6**.

## Stage coverage

- **L3 is not validated.** The optional DeepSeek call is not exercised by the
  published scorecard and returned HTTP 402 in the test environment. There is no
  provider abstraction beyond DeepSeek.
- **The input guard inspects user-role string content only** in the proxy.
  System messages, assistant history, tool/function-call arguments, and
  multimodal content are not inspected. That is a bypass for any deployment that
  accepts those inputs.
- **Streaming output guarding is bounded.** Chunks are relayed before inspection;
  text already sent within the last `TETRA_PROXY_INSPECT_EVERY` characters (512
  by default) cannot be recalled. Non-streaming guarding is post-hoc: the
  completion already exists before it is swapped.
- **Session context is in-memory.** Multi-turn context lives in a per-process
  `SessionManager`; it is not shared across workers or replicas and does not
  survive a restart.

## Operational limits

These matter only if the HTTP proxy is exposed beyond a trusted machine. They are
listed for completeness; they are not requirements for publishing the artifact.

- **No authentication, tenancy, metering, or rate limiting.** `_check_auth()` and
  `_meter()` are no-ops. This is intentional for a research skeleton and is
  called out in the README.
- **Credential pass-through.** If `TETRA_PROXY_UPSTREAM_KEY` is unset, the
  caller's `Authorization` header is forwarded upstream. Bind to localhost or set
  a server key if that is not desired.
- **Default bind is `0.0.0.0`** in `service.py`'s `__main__` path. Use
  `--host 127.0.0.1` for local-only use.
- **Memory scales per worker.** Each process loads its own embedding model, the
  L2 index, and the full 325k-string corpus list. Multiple workers duplicate that
  footprint.
- **Readiness is not gated.** `/healthz` always reports `"status": "ok"`;
  inspect the `layers` values for error strings.
- **Fail-closed can take everything down.** A missing or corrupt index blocks all
  traffic when `TETRA_FAIL_CLOSED=true` (the default).
- **No CI, lockfile, container, or deployment manifest.** Tests must be started
  manually; `requirements.txt` uses ranges.
- **No metrics, tracing, or audit log.** Logging is basic.

## Data and provenance

- The **325,445-row L2 corpus has no documented origin or licence** and is not
  redistributed. Only a 300-row sample ships.
- The curated harmful-output corpora also lack per-file provenance.
- AdvBench and HarmBench retain their own terms and attribution requirements.
- See [Data and provenance](data-and-provenance.md).

## Product status

TETRA is **not competitive** with current guardrails:

- Llama Prompt Guard 2 — roughly 97.5% recall at ~1% FPR, free.
- NVIDIA NeMo Guardrails, Guardrails AI.
- Lakera, acquired by Check Point for roughly $202M.
- ProtectAI LLM Guard — closest analogue; archived July 2026.

It is kept as a record of the engineering, not as a replacement.

## What to fix next, in order

1. **Generalisation.** Improve held-out paraphrase recall without raising benign
   false positives; report both every time.
2. **Multilingual and homoglyph coverage.** Normalise non-English attacks and
   widen the confusable table.
3. **False-positive rescue.** Extend pair-based defensive-intent rules; make the
   benign set part of the regression suite.
4. **Input surface.** Inspect system messages and tool-call arguments in the
   proxy, not just user strings.
5. **L3.** Either validate a real provider or remove the optional stage from the
   claimed pipeline.
6. **Provenance.** Resolve the L2 corpus origin and terms before any full release.
7. **Operational hygiene (only if deployed).** Localhost default, no credential
   pass-through, readiness gating, shared session store, and a pinned container.

## What is actually reliable

- The pure input API (`guard_input`) and output API (`guard_output`).
- Deterministic L0 normalisation and L1 scoring, both explainable.
- The L4 dual-anchor output check on the curated corpora.
- The proxy's request/streaming behaviour (9/9 end-to-end checks).
- The 20-example pipeline smoke test.

These are enough for experimentation and for the record. They are not enough for
an unattended security boundary.
