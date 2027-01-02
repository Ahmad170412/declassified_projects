# Architecture

WIRETAP is an **intercept → modify → resend proxy** for HTTP(S) traffic.
It wraps [mitmproxy](https://mitmproxy.org/) as the interception engine,
adds a thread-safe state machine around captured flows, and exposes everything
through a vanilla-JS Flask web console running on `127.0.0.1`.

---

## Data flow

```
Browser / curl ──► mitmproxy (127.0.0.1:8080) ──► InterceptAddon ──► FlowStore
                                               │                   │
                                               ▼                   ▼
                                        auto-forward timer      Flask JSON API / UI
                                               │                   │
                                               ▼                   ▼
                              upstream server (edited request) ◄─── console actions
                                               │
                                               ▼
                                       Response ──► FlowStore ──► Console
```

1. **mitmproxy** sees every HTTP/1.1 or HTTP/2 request. WebSocket frames are
   not intercepted.
2. The **InterceptAddon** decides whether to forward or hold the request based
   on the smart filter (`wiretap/filters.py`). Held requests are handed to
   `FlowStore` with state `intercepted`.
3. The **Flask web console** (`wiretap/web/server.py`) polls `FlowStore` every
   650 ms and serves the UI (`wiretap/web/templates/index.html`).
4. The user edits or acts on the flow via keyboard shortcuts (`R`, `E`, `S`,
   `O`, `D`). Each action updates `FlowStore` and schedules a resume/drop
   back onto the mitmproxy loop.
5. Once resolved, the response (if any) is stored back into the flow record
   and becomes visible in the **History** rail.

---

## Thread boundary

mitmproxy runs in its own thread with its own asyncio event loop. The Flask
console runs in the main thread and never touches mitmproxy objects directly.
All communication is scheduled through:

- `runner.resume_flow(flow_id)` — continue a held request upstream
- `runner.drop_flow(flow_id)` — close the client connection without sending

This guarantees that `FlowStore` is only ever read from the Flask thread and
only ever mutated through the scheduled proxy-loop callbacks.

---

## Module map

| Module | Role |
|---|---|
| `main.py` | Entry point: venv re-exec, dependency check, argument parsing |
| `wiretap/cli.py` | Config assembly, logging setup, proxy runner, Chrome launch, Flask server |
| `wiretap/config.py` | `Config` dataclass: ports, paths (CA, sessions, logs, Chrome profile) |
| `wiretap/models.py` | Canonical `RequestModel`, `ResponseModel`, `FlowRecord`, `FlowState` |
| `wiretap/filters.py` | Smart filter: Chrome noise hosts/paths, prefetch, passive assets |
| `wiretap/state.py` | Thread-safe `FlowStore`, state machine |
| `wiretap/storage.py` | Atomic JSON save/load with schema versioning (`Wiretap.flow.v1`) |
| `wiretap/http_utils.py` | Validation, header parsing, safe mitmproxy translation |
| `wiretap/replay.py` | Detached `httpx` replay of saved requests |
| `wiretap/browser.py` | Dedicated Chrome discovery/launch/close with isolated profile |
| `wiretap/proxy/addon.py` | mitmproxy addon: pause, resume, edit application, drop |
| `wiretap/proxy/certs.py` | CA generation, macOS keychain trust check/install |
| `wiretap/proxy/runner.py` | Runs mitmproxy in background thread/event loop |
| `wiretap/web/server.py` | Flask app factory + JSON API |
| `wiretap/web/templates/index.html` | Console markup (black-and-orange, vanilla JS) |
| `wiretap/web/static/app.css` / `app.js` | UI styles and console logic |
| `wiretap/ui/__init__.py` | Rich rendering for `--replay` terminal output |

---

## State machine

```
intercepted ──► modified ──► sending ──► responded
   │           │            │           │
   │           │            │           ▼
   │           │            │         dropped
   │           │            │
   │           ▼            ▼
   └──────────► error ◄────┘
```

- `intercepted` → `modified`: user applied edits via the console.
- `modified` → `sending`: user clicked Resend (or edits applied).
- `sending` → `responded`: upstream replied.
- `sending` → `dropped`: user dropped the request.
- Any state → `error`: network failure, TLS verification failure, or save error.

`intercepted` and `modified` are pending states; `responded`, `dropped`, and
`error` are terminal.

---

## Saved flow format

Saved sessions are written atomically to `runtime/sessions/flow-*.json`
with schema `Wiretap.flow.v1`:

```json
{
  "schema": "Wiretap.flow.v1",
  "id": "flow-20260101-120000-abcd1234",
  "sequence": 1,
  "state": "intercepted",
  "modified": false,
  "created_at": 1735689600.0,
  "updated_at": 1735689600.0,
  "request": {
    "method": "GET",
    "url": "https://example.com/api/v1/thing",
    "headers": [["Host", "example.com"]],
    "body_base64": ""
  },
  "original_request": { ... same shape ... },
  "response": null,
  "error": null
}
```

Bodies are base64-encoded. Saved files are never overwritten — each write
goes to a temp file, fsyncs, then renames atomically.