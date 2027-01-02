# Usage

WIRETAP is a **macOS-only** intercept-modify-resend proxy with a local web console.
It works out‑of‑the‑box on macOS 13+ with Python 3.11+.

---

## Quick start

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

# Run proxy + console + dedicated Chrome
python main.py
```

If port 5000 is taken (common on macOS with AirPlay Receiver), use:

```bash
python main.py --gui-port 5050
```

### Replay a saved flow (no proxy, no console)

```bash
python main.py --replay runtime/sessions/flow-20260101-120000-abcd1234.json
```

Add `--replay-insecure` to skip TLS verification of the target server.

---

## Console keys

| Action | Key | What it does |
|---|---|---|
| **Resend** | `R` | Send the held request upstream as‑is and wait for the response |
| **Edit** | `E` | Open the inline editor for method, URL, headers, and body |
| **Save** | `S` | Write the flow to `runtime/sessions/flow-*.json` (applies pending edits first) |
| **Original** | `O` | Toggle between edited request and original as captured |
| **Drop** | `D` | Close the client connection without sending anything upstream |
| **Auto‑forward** | `Ctrl‑D` (or `--auto-forward N`) | Count down N seconds; if you don’t act, the request is forwarded automatically |

While editing, the form offers **Apply & resend**, **Apply**, and **Discard** (`Esc`).

---

## Editing

- Editing the URL automatically syncs the `Host` header.
- Requests are validated before anything is sent: method token, absolute `http`/`https` URL, header syntax.
- Bodies are edited as UTF‑8 text. Binary bodies are left untouched and cannot be edited as text.
- `Content-Length` is recalculated automatically; `Transfer-Encoding: chunked` is respected.
- Edits only apply while a request is still waiting. Once sent or dropped, it is read‑only (you can still **Save** it).

---

## HTTP API

The console is a plain JSON API; everything the UI does is scriptable:

| Method & path | Purpose |
|---|---|
| `GET /` | Console page |
| `GET /api/flows` | All flows (newest last), pending count, proxy liveness |
| `GET /api/flows/<id>` | One flow with request, original request, response, and `auto_forward_at` |
| `POST /api/flows/<id>/request` | Apply edits to a held request without sending it |
| `POST /api/flows/<id>/resend` | Optionally apply edits, then send it |
| `POST /api/flows/<id>/drop` | Drop a held request |
| `POST /api/flows/<id>/save` | Optionally apply edits, then write the session JSON |

Edit payloads look like `{"method": "POST", "url": "https://…", "headers_text": "Name: Value\n…", "body_text": "…"}`. Omit any field to keep the current value (e.g. binary body stays binary).

Status codes: `422` for invalid edits, `409` for flow already moved on, `404` for unknown flows.