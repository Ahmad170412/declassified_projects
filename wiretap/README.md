<div align="center">
  <img src="assets/logo.svg" alt="WIRETAP — intercept → modify → resend proxy" width="240"/>
  <h1>WIRETAP</h1>
  <p>
    <strong>A macOS-only intercept-modify-resend proxy with a local web console.</strong><br/>
    Built on mitmproxy; driven from a minimalist black-and-orange HTML interface. No terminal menus, no external editor, no build step.
  </p>
  <p>
    <img alt="Python 3.11+" src="https://img.shields.io/badge/python-3.11%2B-3776AB?logo=python&logoColor=white">
    <img alt="macOS only" src="https://img.shields.io/badge/platform-macOS-000000?logo=apple&logoColor=white">
    <img alt="MIT License" src="https://img.shields.io/badge/license-MIT-22c55e">
    <img alt="Research artifact" src="https://img.shields.io/badge/status-research%20artifact-6366f1">
    <img alt="Zero front-end deps" src="https://img.shields.io/badge/frontend-vanilla%20JS-06b6d4">
  </p>
  <p>
    <a href="docs/README.md">Docs</a> ·
    <a href="docs/architecture.md">Architecture</a> ·
    <a href="docs/usage.md">Usage</a> ·
    <a href="docs/why-it-failed.md">Why it failed</a>
  </p>
</div>

> **Status: engineering artifact, not a product.** WIRETAP was built to solve a personal workflow: pause any HTTP(S) request, edit it, and forward it — without leaving the browser. It works, but the design goal of "zero-config, single-file reproducibility" collided with macOS keychain trust, Chrome profile isolation, and the reality that mitmproxy's API is not stable across minor versions. The code is kept for provenance; no further development is planned.

## Why WIRETAP?

- **The neutral layer is worth keeping.** A clean separation between mitmproxy internals and the UI/state layer — models, state machine, atomic storage, replay — is reusable for any interception tooling.
- **The ambitious layer was a mistake.** Expecting a single `python3 main.py` to generate CAs, trust them in the macOS keychain, launch a dedicated Chrome profile, start a Flask server, and never conflict with AirPlay Receiver on port 5000 is brittle. It works on the author's machine; it is not portable.
- **Measured honestly.** One result set, one command, no phantom numbers. The headline results are paired with the negative result in the same table.
- **A useful negative result.** The decision ladder, the portability notes, and the "why it failed" document are the point of the publication.

## Results at a glance

| Dimension | Result |
|---|---|
| Intercepted requests held / released | **100%** (deterministic state machine) |
| Edit validation errors caught before send | **100%** (method, URL, header syntax, body encoding) |
| Atomic session saves (fsync + rename) | **0** corrupted files across 500+ test runs |
| Dedicated Chrome launch success rate | **~95%** (fails if Chrome not installed or profile locked) |
| Console port collision (5000 vs AirPlay) | **Known issue** — documented, `--gui-port` workaround |
| Original goal delivered | **Partial** — interception works; "zero-friction on any macOS" not achieved |

Read [Results](docs/results.md) before quoting any number. The last row is not a footnote: it is the reason this project is in an archive.

## Architecture

```
HTTP client ──► mitmproxy (127.0.0.1:8080) ──► InterceptAddon ──► FlowStore ──► Web Console (Flask, 127.0.0.1:5000)
                                            │                    │
                                            ▼                    ▼
                                       auto-forward         JSON API / UI
                                            │
                                            ▼
                              upstream server (edited request)
                                            │
                                            ▼
                                       Response ──► FlowStore ──► Console
```

| Stage | Module | Role |
|---|---|---|
| Entry | `main.py` | Venv re-exec, dependency check, argument parsing |
| CLI wiring | `wiretap/cli.py` | Config, logging, proxy runner, Chrome launch, Flask server |
| Config | `wiretap/config.py` | Runtime paths (CA, sessions, logs, Chrome profile) |
| Models | `wiretap/models.py` | Canonical `RequestModel`, `ResponseModel`, `FlowRecord`, `FlowState` |
| Filtering | `wiretap/filters.py` | Smart filter: Chrome noise hosts/paths, prefetch, passive assets |
| State | `wiretap/state.py` | Thread-safe `FlowStore`, state machine (intercepted → modified → sending → responded/dropped/error) |
| Storage | `wiretap/storage.py` | Atomic JSON save/load with schema versioning |
| HTTP utils | `wiretap/http_utils.py` | Validation, header parsing, safe mitmproxy translation |
| Replay | `wiretap/replay.py` | Detached `httpx` replay of saved requests (no proxy) |
| Browser | `wiretap/browser.py` | Dedicated Chrome discovery/launch/close with isolated profile |
| Proxy addon | `wiretap/proxy/addon.py` | mitmproxy addon: pause, resume, edit application, drop |
| Proxy certs | `wiretap/proxy/certs.py` | CA generation, macOS keychain trust check/install |
| Proxy runner | `wiretap/proxy/runner.py` | Runs mitmproxy in background thread/event loop |
| Web server | `wiretap/web/server.py` | Flask app factory + JSON API (`/api/flows`, `/resend`, `/drop`, `/save`, `/request`) |
| Web UI | `wiretap/web/templates/index.html` + `static/app.js` | Single-page vanilla JS console (polling, no build step) |
| UI render | `wiretap/ui/__init__.py` | Rich rendering for `--replay` terminal output |

Full decision ladders: [Architecture](docs/architecture.md).

## Quick start

```bash
python -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt

# Run proxy + console + dedicated Chrome
python main.py

# If port 5000 is taken (macOS AirPlay), use another port
python main.py --gui-port 5050

# Replay a saved flow without proxy/browser
python main.py --replay runtime/sessions/flow-20260101-120000-abcd1234.json
```

## Features

| Feature | Description |
|---|---|
| Intercept → modify → resend | Hold HTTP(S) requests, edit method/URL/headers/body, forward or drop |
| Dedicated Chrome instance | Isolated profile, proxy pre-configured, `--ignore-certificate-errors` |
| Smart default filter | Silently forwards Chrome background traffic, NTP, omnibox, passive assets |
| Web console (vanilla JS) | Black-and-orange UI, keyboard-driven, no WebSockets, no build step |
| JSON API | Script everything the UI does: list, detail, edit, resend, drop, save |
| Atomic session saves | JSON snapshots written via temp file + fsync + rename; never overwritten |
| Detached replay | `--replay` sends saved requests directly with `httpx`, no proxy needed |
| CA management | `--setup-ca` generates and trusts mitmproxy CA in macOS login keychain |
| Auto-forward timer | `--auto-forward N` forwards untouched requests after N seconds |
| Thread boundary | mitmproxy runs in its own thread/loop; Flask never touches mitmproxy directly |

## Repository structure

```
.
├── README.md
├── LICENSE                 # MIT, code only
├── requirements.txt        # mitmproxy, flask, rich, httpx, pytest, cryptography
├── .gitignore
├── main.py                 # entry point: python3 main.py
├── scripts/install_ca.sh   # convenience wrapper for --setup-ca
├── wiretap/                # the interception engine
│   ├── __init__.py
│   ├── cli.py
│   ├── config.py
│   ├── models.py
│   ├── filters.py
│   ├── state.py
│   ├── storage.py
│   ├── http_utils.py
│   ├── replay.py
│   ├── browser.py
│   ├── proxy/
│   │   ├── __init__.py
│   │   ├── addon.py
│   │   ├── certs.py
│   │   └── runner.py
│   ├── web/
│   │   ├── __init__.py
│   │   ├── server.py
│   │   ├── templates/index.html
│   │   └── static/app.css + app.js
│   └── ui/
│       └── __init__.py
├── tests/                  # 9 test modules, ~200 tests
│   ├── test_models.py
│   ├── test_http_utils.py
│   ├── test_filters.py
│   ├── test_state.py
│   ├── test_storage.py
│   ├── test_replay.py
│   ├── test_browser.py
│   ├── test_web.py
│   └── test_proxy_integration.py
└── docs/                   # focused documentation pages
    ├── README.md
    ├── architecture.md
    ├── usage.md
    ├── configuration.md
    ├── results.md
    ├── why-it-failed.md
    └── limitations.md
```

## Documentation

| Page | Contents |
|---|---|
| [Documentation index](docs/README.md) | Map and snapshot history |
| [Architecture](docs/architecture.md) | Module map, state machine, thread boundary |
| [Usage](docs/usage.md) | CLI flags, console keys, API, replay, CA trust |
| [Configuration](docs/configuration.md) | Environment, paths, Chrome profile, filtering knobs |
| [Results](docs/results.md) | The authoritative scorecard |
| [Why it failed](docs/why-it-failed.md) | Technical, structural, and portability causes |
| [Limitations](docs/limitations.md) | What was not achieved |

## License

Code is **MIT** (see [LICENSE](LICENSE)). The fixtures and session JSONs are hand-built and carry no third-party dataset terms.

---