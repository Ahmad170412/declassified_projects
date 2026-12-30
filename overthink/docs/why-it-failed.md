# Postmortem — Why Overthink Was Abandoned

**Decision:** discontinue the fork, publish the snapshot as a declassified project, and put time elsewhere. This was not a single crash or an unfixable bug — the core fetch still worked on 2026-12-30. It was a strategic and engineering-cost call.

## Context

Overthink forked [`instagram_monitor`](https://github.com/misiektoja/instagram_monitor) v4.2.2 (upstream commit `8c00d97`, 2026-12-14) to make a simpler, single-target, anonymous monitor with a local media archive and a point-and-click dashboard. It introduced `config.json`, the `targets/<username>_LIVE` layout, per-kind download caps, a `locked` toggle, and a portfolio dashboard card, while removing email/webhook notifications, proxies, browser session login, and the terminal dashboard. The fork was never committed; all changes remained in the working tree when the project was shelved on 2026-12-30.

## Reasons for abandonment

### 1. Upstream did continuous monitoring better

Upstream `instagram_monitor` is actively released and already covers the whole job: scheduled checks, change detection, media downloads, email/webhook/ntfy alerting, logged-in and browser-session modes, proxy support, Docker packaging, CI, and documentation. Its release notes record ongoing fixes for Instagram's breaking changes (for example, the September 2026 retirement of `api/v1/users/web_profile_info/` and the 4.2 signed-in/no-login fixes). The fork subtracted those capabilities rather than improving them — the result was strictly less capable than `pip install instagram_monitor`.

### 2. No durable moat in continuous Instagram monitoring

The market is already served at both ends: enterprise social listening (Brandwatch, Meltwater, Sprout Social, Brand24, Mention), general OSINT/analysis tools (Osintgram v2, Toutatis), downloaders/libraries (Instaloader, instagrapi), and paid data APIs (e.g. HikerAPI, managed scraping APIs) for reliability. Continuous monitoring of a specific account is a small, well-covered niche; there was no clear product or audience that justified maintaining a fork.

### 3. Instagram maintenance is an ongoing treadmill, not a build

Every scraper in this space breaks on a rolling cycle: GraphQL `doc_id` rotation, TLS fingerprinting, logged-out rate limits, and session challenges. Upstream absorbs that cost across a broad user base; a private fork absorbs it alone. Paying a data API or tracking upstream releases is cheaper than owning the endpoint layer for a single-target tool.

### 4. The removal strategy left a narrower tool than advertised

Stripping outbound notifications removed the main practical value of *continuous* monitoring — you had to keep the dashboard open to see changes. With login and proxies disabled too, anonymous polling is limited by Instagram's rate caps, so the fork sat in an awkward middle ground: too restricted for serious monitoring, too much machinery for a periodic Instaloader pull.

### 5. Accumulated engineering debt

The fork was produced by large scripted deletions rather than a clean refactor, leaving defects that would have to be paid down before any public release:

- **Lint:** `ruff check --output-format=concise instagram_monitor.py` reports 25 errors — 11 unused imports, 4 redefinitions, and 10 `F821`/`F841` errors in orphaned, unreachable fragments left after early `return`s (references to `args`, `key`, `existing_mtimes`, `both_exist`). They do not crash at runtime but fail CI.
- **Tests:** 7 upstream test modules were deleted and others edited; the remaining suite still exercises removed features. `python3 -m pytest -v -m "not e2e" --disable-warnings` produced 27 failures in the first 10% of tests and then stalled on `test_config_file_none_disables_discovery` (run exceeded 3 minutes). The fork's own focused tests passed: `python3 -m pytest -q tests/test_dashboard_endpoints.py tests/test_notifications_removed.py` → 103 passed (97 dashboard endpoints, 6 removal contract).
- **Docs/port drift:** code defaults to `WEB_DASHBOARD_PORT = 5000`, while `docker-compose.yml` and `docs/usage.md` still describe port 8000; upstream docs describe notifications, sessions, and proxies that no longer exist.
- **Working tree:** all fork work was uncommitted, with runtime artifacts (`config.json`, `targets/`, `local/test_artifacts/`) mixed into the source tree.

### 6. Opportunity cost

Continuing meant maintaining a divergent 18k-line single-file fork solely to save a small amount of configuration complexity, while upstream already solved the same problem and kept up with Instagram. That time had better value elsewhere.

## What worked and what is worth keeping

- Live verification on 2026-12-30: anonymous fetch of `mrbeast` succeeded (542 posts, 91.9M followers), dashboard served on `127.0.0.1:5000`, `/` and `/api/status` returned 200.
- The `config.json` + `locked` model and `targets/<username>_LIVE` storage directory are clean, understandable ideas for a single-target archive; per-kind download caps prevent runaway disk use.
- All outbound delivery was made inert by construction and covered by `tests/test_notifications_removed.py` — a useful boundary if a strictly local tool is ever needed again.

## Recommendation to readers

- **Continuous monitoring with alerts:** use upstream `instagram_monitor`.
- **On-demand account investigation:** use Osintgram v2 (requires a HikerAPI key or an `instagrapi` login) or Instaloader for public media.
- **Production reliability:** use a managed Instagram data API rather than maintaining private scraping endpoints.
- **This repo:** read it as an archive of a single-target, localhost-only design; do not deploy it as a live system.
