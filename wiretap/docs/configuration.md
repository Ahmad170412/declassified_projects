# Configuration

WIRETAP is configured entirely through command‑line arguments (see `python main.py --help`) and a few environment variables. There is no config file.

---

## Command‑line options

| Flag | Default | Purpose |
|---|---|---|
| `--host` | `127.0.0.1` | Proxy listen host |
| `--port` | `8080` | Proxy listen port |
| `--gui-port` | `5000` | Web console port (must differ from `--port`) |
| `--no-open` | off | Do not open the console in the default browser |
| `--confdir` | `~/.Wiretap/mitmproxy` | Directory for the proxy CA certificate |
| `--sessions-dir` | `runtime/sessions` | Directory for saved flow JSON files |
| `--no-browser` | off | Do not launch the dedicated Chrome instance |
| `--chrome-path` | auto‑detect | Path to Google Chrome executable |
| `--keep-browser` | off | Leave the dedicated Chrome running on exit |
| `--intercept-all` | off | Intercept every request (disable smart filter) |
| `--auto-forward` | `0` (off) | Auto‑forward untouched intercepted request after N seconds |
| `--response-timeout` | `30` | Console wait time for response before marking "still waiting" |
| `--ssl-insecure` | off | Do not verify upstream TLS certificates |
| `--setup-ca` | off | Generate CA, add to macOS keychain as trusted, then exit |
| `--replay` | off | Replay a saved flow JSON directly, then exit |
| `--replay-insecure` | off | With `--replay`, skip TLS verification |

---

## Environment variables

| Variable | Default | Purpose |
|---|---|---|
| `WIRETAP_CONFDIR` | `~/.Wiretap/mitmproxy` | Proxy CA directory |
| `WIRETAP_SESSIONS_DIR` | `runtime/sessions` | Saved flow directory |
| `WIRETAP_CHROME_PROFILE` | `~/.Wiretap/chrome-profile` | Chrome profile directory |
| `WIRETAP_CHROME_PATH` | auto‑detect | Chrome executable path |
| `WIRETAP_LOG_LEVEL` | `INFO` | Logging level for `wiretap`, `mitmproxy`, `werkzeug` |

---

## Default paths

| Resource | Path |
|---|---|
| Proxy CA | `~/.Wiretap/mitmproxy/mitmproxy-ca-cert.pem` |
| Chrome profile | `~/.Wiretap/chrome-profile` |
| Saved sessions | `<project-root>/runtime/sessions/` |
| Logs | `<project-root>/runtime/logs/wiretap.log` (rotated, 1 MB × 2) |

---

## Smart filter

By default, the filter (`wiretap/filters.py`) silently forwards:

- Chrome background services (Safe Browsing, updates, optimization guide, …)
- New Tab Page / OneGoogle / omnibox suggestions
- Prefetch/prerender (`Sec-Purpose` header)
- Passive page assets (`Sec-Fetch-Dest`: `script`, `style`, `image`, `font`, `media`, `manifest`, `report`, etc.)
- `/favicon.ico`

To intercept everything, pass `--intercept-all`.

---

## CA trust

`--setup-ca` generates the mitmproxy CA and adds it to the macOS **login keychain** as a trusted root for SSL. macOS may ask for your password/keychain approval. Remove it later in **Keychain Access** if you no longer want it trusted.

Alternatively, run `./scripts/install_ca.sh` which wraps the same logic.