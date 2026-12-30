# Architecture (Overthink snapshot)

Single-process Python application built on `instagram_monitor` v4.2.2. One module (`instagram_monitor.py`) contains the CLI, configuration loaders, Instagram fetch/detection logic, and Flask dashboard; `templates/index.html` is the dashboard UI.

## Runtime model

```text
                       config.json  (single target + download settings)
                              |
CLI flags > config.json > module defaults
                              |
                  main() [instagram_monitor.py]
                    |                       |
      monitoring loop(s)             web_ui_server thread (Flask)
      - interval ~90 min            127.0.0.1:5000
      - per-target recheckers       templates/index.html + /api/*
      - anonymous HTTP via          WEB_DASHBOARD_DATA (in-memory)
        Instaloader + curl_cffi      WEB_DASHBOARD_MEDIA_FILES (token map)
                    |                       |
                    +--> targets/<user>_LIVE/{media/posts,media/stories,json}
```

- **Web server:** `start_web_dashboard_server()` creates the Flask app via `create_web_dashboard_app()` and runs it in a daemon thread named `web_ui_server` through `run_flask_quietly(..., threaded=True)`. Defaults: `WEB_DASHBOARD_HOST = '127.0.0.1'`, `WEB_DASHBOARD_PORT = 5000`. Host-header validation restricts requests to loopback names or `WEB_DASHBOARD_ALLOWED_HOSTS` (DNS-rebinding protection). There is no authentication.
- **Monitoring:** main loop polls targets on a randomized interval (`check_interval` in `config.json`, e.g. 5400 s ± jitter), runs detection passes, and writes state into shared dictionaries guarded by `WEB_DASHBOARD_DATA_LOCK` and `DASHBOARD_DATA_LOCK`. Dashboard-triggered rechecks spawn daemon `rechecker:<user>` threads.
- **Media serving:** local files are not served by path; `register_dashboard_media_file()` maps them to opaque tokens under `/media/<token>`, bounded by `WEB_DASHBOARD_MEDIA_LIMIT` (LRU eviction).
- **Networking:** anonymous mode (`skip_session: true`), HTTP backend `curl_cffi` with `impersonate: auto -> safari`, TLS verification on by default. `get_proxies()` and `get_media_proxies()` always return `{}` — all traffic is direct.

## Configuration precedence

1. Module defaults (`instagram_monitor.py`, e.g. `WEB_DASHBOARD_PORT = 5000`, `OVERTHINK_DOWNLOAD_*`).
2. Upstream config file (`instagram_monitor.conf` via `--config-file` / discovery) when present.
3. Overthink `config.json`, loaded by `load_overthink_config()` unless `--config-file none` disables config discovery.
4. Explicit CLI flags, reapplied afterwards via `apply_diagnostic_cli_overrides()` / `apply_timing_cli_overrides()` so flags win.

`_overthink_config_path()` resolves in order: `OVERTHINK_CONFIG` env var → `OVERTHINK_CONFIG_PATH` global → `config.json` beside `instagram_monitor.py`. `save_overthink_config()` writes atomically via a temp file and preserves unknown keys.

### `config.json` schema

| Key | Type | Effect |
| --- | --- | --- |
| `target` | string | Single Instagram username to monitor |
| `locked` | bool | Freezes target-config edits via the dashboard; the lock toggle itself still works |
| `skip_session` | bool | Anonymous (no-login) mode |
| `check_interval` | number | Poll interval in seconds (> 0) |
| `output_dir` | string | Base directory for `targets/<user>_LIVE`; empty = CWD |
| `session_username` | string | Upstream session user field (unused in anonymous mode) |
| `download_enabled` | bool | Master download switch |
| `download_posts`, `download_reels`, `download_stories` | bool | Per-kind download switches |
| `max_posts_per_check`, `max_reels_per_check` | int | Per-check backfill caps by kind |
| `max_download_mb` | int | Legacy combined per-file cap; seeds both per-kind caps |
| `max_post_download_mb`, `max_reel_download_mb` | int | Independent per-file caps in MB |

`load_overthink_config()` ignores malformed values and unknown keys; only a missing/bad JSON file is a silent no-op.

## Storage layout

`live_target_dirs(username, output_dir)` defines the single-target archive layout:

```text
targets/<username>_LIVE/
├── media/
│   ├── posts/          # downloaded post/reel images and videos, including carousel slides
│   └── stories/        # downloaded story images and videos
└── json/               # follower/following baselines and saved state
```

`_run_instagram_monitor_pass` resolves `images_dir`/`videos_dir` from this layout when no legacy `OUTPUT_DIR` / `user_root_path` is in play. Profile pictures are served preferentially from the locally downloaded file via `dashboard_profile_pic_url()`.

## Dashboard HTTP API

Defined inside `create_web_dashboard_app()`:

| Route | Method | Purpose |
| --- | --- | --- |
| `/` | GET | Dashboard HTML (`templates/index.html`) |
| `/api/status` | GET | Live target status, counts, timestamps |
| `/api/follow-analysis/<username>` | GET | Follow relationship analysis |
| `/api/trigger-check` | POST | Immediate recheck of a target |
| `/api/targets` | GET, POST | List / add targets |
| `/api/targets/<username>` | DELETE | Remove a target |
| `/api/monitoring/start`, `/api/monitoring/stop` | POST | Start / stop monitoring |
| `/api/settings` | GET, POST | Read / change live settings |
| `/api/media` | GET | Media listing |
| `/media/<token>` | GET | Token-gated local media file |
| `/api/target-config` | GET, POST | Overthink single-target config + `locked` toggle (persists to `config.json`) |
| `/api/test-email`, `/api/test-webhook` | POST | Removed — always return HTTP 410 |

## Removal boundary (Overthink contract)

Overthink deliberately made outbound delivery inert. `tests/test_notifications_removed.py` locks in that `send_email`, `send_webhook`, `send_notification_channels`, story/error/session notifiers all fail or return False, proxy helpers always yield direct connections, and the two test endpoints return 410. The terminal dashboard and browser session import paths were also stripped. Consequently, monitoring results surface only in stdout/logs and the local dashboard — there are no push alerts.
