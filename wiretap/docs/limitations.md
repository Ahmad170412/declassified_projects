# Limitations

| Area | Limitation | Status |
|---|---|---|
| Operating systems | macOS only. Chrome launch, keychain CA trust, and venv re‑exec are macOS‑specific. | Not supported |
| Protocols | HTTP/1.1 and HTTP/2 are intercepted; WebSocket frames are not. | Not implemented |
| Editing scope | Request interception only. Responses are captured and displayed but not paused or editable. | By design |
| Response editing | Cannot pause or modify responses. | Not implemented |
| Binary body editing | Binary bodies are preserved but cannot be edited as text in the console. | Known limitation |
| Console port | Default port 5000 conflicts with macOS AirPlay Receiver; must use `--gui-port` on affected machines. | Documented workaround |
| Console authentication | None. Bound to `127.0.0.1` only; anyone who can reach the port can view/edit traffic. Do not expose to a network. | By design (local‑only tool) |
| Browser dependency | Dedicated Chrome launch requires Google Chrome installed; `--no-browser` falls back to manual proxy configuration. | Optional |
| Concurrency | No concurrency limits configured; heavy traffic may overwhelm the console’s 650 ms poll interval. | Not tuned |
| Long‑term stability | Rotated logs (1 MB × 2); session storage grows unbounded with saved flows. | Not managed |
| Packaging | No packaging layer (no `pyproject.toml`, no `pip install`). `main.py` is the single supported entry point. | Intentional |

---

## What was deliberately not built

- **Automatic port conflict resolution.** The tool reports the conflict and exits; you must pass `--gui-port`.
- **Auto‑launch of system proxy settings.** Users must configure their client (curl, browser, app) to point at `127.0.0.1:8080` manually.
- **Authentication / authorization for the console.** Intentionally local‑only.
- **Response modification.** Keeps the tool simple; responses are read‑only for inspection.
- **WebSocket interception.** Out of scope for the original request‑interception goal.
