# Repository Structure

Layout of `instagram_monitor/` as snapshotted on 2026-12-30. The git repository root is `instagram_monitor/` itself; the parent `Overthink/` directory is not a git repository.

```text
Overthink/
└── instagram_monitor/                 # git repo (upstream HEAD 8c00d97, v4.2.2, 2026-12-14)
    ├── instagram_monitor.py           # entire application: CLI, scraper, Flask dashboard (~18,400 lines)
    ├── config.json                    # Overthink single-target config (untracked runtime input)
    ├── templates/index.html           # Overthink single-page dashboard template (modified)
    ├── instagram_profile_pic_empty.jpg
    ├── requirements.txt / pyproject.toml
    ├── Dockerfile / docker-compose.yml
    ├── mkdocs.yml                     # upstream docs site config
    ├── docs/                          # upstream MkDocs docs + this archive's README.md,
    │                                  # ARCHIVE.md, repo-structure.md, architecture.md, why-it-failed.md
    ├── tests/                         # upstream pytest suite, partially pruned/edited for the fork
    ├── targets/<username>_LIVE/       # generated media + JSON baselines (runtime data)
    ├── local/test_artifacts/          # generated test artifacts (runtime data)
    ├── demo/, assets/, grc/, .github/
    └── README.md, RELEASE_NOTES.md, SECURITY.md, ... (upstream project docs)
```

## Upstream vs. Overthink

`git diff` against `8c00d97` is uncommitted. Overthink changed 16 tracked paths:

- **Modified:** `instagram_monitor.py` (+1,025 / −4,853), `templates/index.html` (+1,034 / −2,083), `tests/conftest.py`, `tests/README.md`, `tests/test_browser_e2e.py`, `tests/test_dashboard_endpoints.py`, `tests/test_documentation.py`, `tests/test_follow_analysis.py`, `tests/test_follow_list_browser.py`.
- **Deleted upstream test modules:** `test_anonymous_session_proxy.py`, `test_email_html.py`, `test_notification_receipts.py`, `test_notifications.py`, `test_signed_in_session_proxy.py`, `test_smtp_error_privacy.py`, `test_webhook_delivery.py`.
- **Added:** `tests/test_notifications_removed.py` (6 tests asserting the removal contract), `config.json`, `targets/`.

The fork replaced the upstream config-file + `.env` model with `config.json`, added the `targets/<username>_LIVE` download layout and `/api/target-config` endpoint, and stripped notifications, proxies, session login, and the terminal dashboard.

## Publishing checklist

1. **Decide commit vs. bundle:** all Overthink code changes currently sit uncommitted in the working tree. Commit them before publishing from git, or export a clean archive of the source files.
2. **Exclude runtime data:** remove or gitignore `config.json`, `targets/`, `local/test_artifacts/`, `instagram_monitor_*.log`, `dashboard.lock`, and any `.env`. None of these are source; they may contain target names and downloaded media.
3. **Keep the archive docs:** `docs/README.md`, `docs/ARCHIVE.md`, `docs/repo-structure.md`, `docs/architecture.md`, `docs/why-it-failed.md`, and the README banner explain that this is a discontinued fork, not a live project.
4. **Optionally add to `mkdocs.yml` nav:** the upstream MkDocs nav lists only upstream pages; the four archive docs are plain Markdown and readable directly on the host.
5. **License:** upstream is GPL-3.0-or-later (`LICENSE`); preserve it and `THIRD_PARTY_NOTICES.md` in any public copy.
