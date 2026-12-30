# Archive Notice — Overthink (`instagram_monitor` fork)

**Status: Declassified / discontinued. Public for reference only; no maintenance, no bug fixes, no support.**

This repository is a private fork ("Overthink") of [`instagram_monitor`](https://github.com/misiektoja/instagram_monitor) v4.2.2 (GPL-3.0-or-later), snapshotted on 2026-12-30. It was a single-target, no-login Instagram monitor with a local Flask web dashboard and automatic media archiving. Development stopped; the upstream project is actively maintained and supersedes this fork.

## Why it was retired

In short: upstream `instagram_monitor` did continuous monitoring better, the field has no durable moat, and the time was better spent elsewhere. The full rationale is in [why-it-failed.md](why-it-failed.md).

- Upstream 4.2.2 already provided scheduled checks, alerting, session login, proxy support, Docker packaging, CI, and active fixes for Instagram endpoint changes. This fork removed most of that instead of improving it.
- The remaining value — anonymous polling of one account with local media archiving — is a narrow niche between Instaloader/Osintgram and paid Instagram data APIs.
- Ongoing maintenance of an Instagram scraper (GraphQL `doc_id` rotation, TLS fingerprinting, rate limits) is a recurring cost, not a one-off build.

## What this snapshot contains

| Capability | State |
| --- | --- |
| Anonymous single-target polling and profile reporting | Works (verified live against `mrbeast`, 2026-12-30) |
| Local media download (posts, reels, stories, carousel slides) with per-kind caps | Works |
| Flask dashboard on `127.0.0.1:5000`, target switching, live settings, recheck trigger | Works (97/97 `test_dashboard_endpoints.py` pass) |
| `config.json` single-target settings with `locked` toggle | Works |
| Email / webhook notifications | Removed (senders inert; test endpoints return HTTP 410) |
| Logged-in sessions, browser session import, proxies | Disabled (direct traffic only) |
| Terminal dashboard | Removed |
| Upstream test suite, docs, Docker/port assumptions | Out of sync; see [why-it-failed.md](why-it-failed.md) |

## Inspecting the snapshot

From `instagram_monitor/`:

```sh
python3 -m pytest -q tests/test_dashboard_endpoints.py tests/test_notifications_removed.py
python3 instagram_monitor.py --web-dashboard --web-dashboard-port 5000
```

Startup loads `config.json` next to `instagram_monitor.py`. Point `OVERTHINK_CONFIG` at another file to run without touching this snapshot's config, and `--config-file none` skips Overthink config loading. The dashboard binds `127.0.0.1` with no authentication; do not expose port 5000 beyond localhost.

## Before publishing

`config.json`, `targets/`, `local/test_artifacts/`, and `*.log` are runtime data, not source. They can contain monitored usernames and downloaded media. They were excluded from the published folder — see [repo-structure.md](repo-structure.md).

## Documentation

- [README.md](README.md) — documentation index
- [repo-structure.md](repo-structure.md) — file layout, upstream vs. fork changes, publishing checklist
- [architecture.md](architecture.md) — runtime model, config precedence, storage, dashboard API
- [why-it-failed.md](why-it-failed.md) — why the project was abandoned and what to use instead
- `docs/*.md` (other files) — upstream v4.2.2 documentation, retained unmodified as historical context; they describe upstream features that this fork removed
