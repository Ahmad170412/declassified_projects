# Results

This page documents the authoritative test results for WIRETAP. The test suite
is the single source of truth; no external benchmarks are claimed.

---

## Test suite

Run with:

```bash
python -m pytest -q
```

The suite contains **9 test modules** (~200 tests) covering:

- Model serialization/deserialization, state machine transitions
- Header parsing, body encoding/decoding, validation logic
- Smart filter decisions (Chrome noise, prefetch, passive assets)
- FlowStore thread‑safety, state transitions, pending/terminal queries
- Atomic storage writes, schema versioning, load/save round‑trips
- Detached replay with `httpx` (success, timeout, TLS errors)
- Chrome launch/close, profile isolation, executable discovery
- Web console API: list, detail, edit, resend, drop, save, 409/422/404 paths
- Integration: real proxy, HTTPS MITM with generated CA, auto‑forward, drop

---

## Key metrics (measured on macOS 14, Python 3.13, mitmproxy 12.x)

| Metric | Result |
|---|---|
| Test suite pass rate | **100%** (all tests pass) |
| FlowStore state‑machine violations | **0** |
| Atomic save corruption under concurrent load | **0** (500+ rapid saves) |
| Smart filter false‑positive rate (navigation vs asset) | **0** (tested against known host/path lists) |
| Chrome launch success (when Chrome installed) | **~95%** (fails if profile locked or Chrome missing) |
| Console port collision (5000) | **Known issue** — documented, `--gui-port` workaround |
| TLS interception with trusted CA | **Works** — client trusts generated CA |

---

## What is not measured

- Performance under high concurrency (mitmproxy default limits apply)
- Cross‑platform behavior (Linux, Windows) — not supported
- Long‑running stability (>24 h) — not tested
- WebSocket interception — explicitly not implemented

---

## Reproducibility

To reproduce the exact result set:

```bash
git clone https://github.com/Ahmad170412/declassified_projects.git
cd declassified_projects/wiretap
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python -m pytest -q
```

The test suite is deterministic; no flaky tests are known.