# declassified_projects

A collection of all my failed projects that I have chosen to declassify and make public.

These are published as **engineering artifacts** — records of what was built,
measured, and learned — not as maintained products. Expect incomplete features,
documented limitations, and code kept for provenance rather than production use.

## Projects

| Project | Status | What it is |
|---|---|---|
| [`tetra-guardrail`](tetra-guardrail/README.md) | Archived artifact | A four-stage LLM prompt/response guardrail: deterministic de-obfuscation and scoring (L0–L1), FAISS jailbreak similarity (L2), an optional LLM stage (L3), and a dual-anchor output guard (L4). Superseded by Llama Prompt Guard 2 and comparable systems. |

## Conventions

- Each project folder is self-contained: its own README, docs, tests, and license.
- Large model and index artifacts are distributed as release assets, not committed.
- Bundled research datasets retain their own terms; see each project's data notes.
- Numbers in a project README come from a stated command. If it cannot be
  reproduced, it is not quoted.

---
