# declassified_projects

A collection of all my failed projects that I have chosen to declassify and make public.

These are published as **engineering artifacts** — records of what was built,
measured, and learned — not as maintained products. Expect incomplete features,
documented limitations, and code kept for provenance rather than production use.

## Projects

| Project | Status | What it is |
|---|---|---|
| [`tetra-guardrail`](tetra-guardrail/README.md) | Archived artifact | A four-stage LLM prompt/response guardrail: deterministic de-obfuscation and scoring (L0–L1), FAISS jailbreak similarity (L2), an optional LLM stage (L3), and a dual-anchor output guard (L4). Superseded by Llama Prompt Guard 2 and comparable systems. |
| [`justify`](justify/README.md) | Archived artifact | Passive pcap capture engine: deterministic replay, hand-rolled L2/L3/L4 decoding, frozen events, and isolated sinks. The original AI-use-attribution goal was never built; documented as a technical and ethical failure. |
| [`overthink`](overthink/README.md) | Archived artifact | Single-target, anonymous Instagram monitor and local media archive (fork of `instagram_monitor` 4.2.2) with a Flask dashboard on port 5000; alerting, sessions and proxies were stripped and the fork was retired in favour of upstream. |
| [`wiretap`](wiretap/README.md) | Archived artifact | macOS-only intercept-modify-resend proxy built on mitmproxy, driven from a local web console (Flask + vanilla JS). Smart filter for Chrome noise, dedicated Chrome instance, atomic session saves, and detached replay. Original goal not portable; documented in `docs/why-it-failed.md`. |
| [`sovietsound`](sovietsound/README.md) | Archived artifact | Acoustic geolocation from the Doppler tones of propeller aircraft. Decodes a recording, whitens the 40-450 Hz spectrogram, fits Doppler sweeps, and matches them against historical ADS-B tracks. Abandoned: no real use case, too costly to develop and maintain, no ROI. |

## Conventions

- Each project folder is self-contained: its own README, docs, tests, and license.
- Large model and index artifacts are distributed as release assets, not committed.
- Bundled research datasets retain their own terms; see each project's data notes.
- Numbers in a project README come from a stated command. If it cannot be
  reproduced, it is not quoted.

---
