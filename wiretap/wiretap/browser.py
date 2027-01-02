"""Launch a dedicated Chrome instance wired to the Wiretap proxy."""

from __future__ import annotations

import copy
import json
import os
import shutil
import signal
import subprocess
import sys
from pathlib import Path
from typing import Any


class BrowserError(RuntimeError):
    pass


# Applied to the dedicated profile before launch. Keeps Chrome from restoring
# old tabs, opening the New Tab Page, or querying search suggestions, which
# otherwise produce constant background traffic through the proxy.
_PROFILE_PREFERENCES: dict[str, Any] = {
    "search": {"suggest_enabled": False},
    "translate": {"enabled": False},
    "session": {"restore_on_startup": 4, "startup_urls": ["about:blank"]},
    "homepage": "about:blank",
    "homepage_is_newtabpage": False,
    "ntp": {"num_personal_suggestions": 0},
    "browser": {"has_seen_welcome_page": True},
    "profile": {"exit_type": "Normal", "exited_cleanly": True},
}


def _merge_preferences(target: dict[str, Any], overrides: dict[str, Any]) -> None:
    for key, value in overrides.items():
        if isinstance(value, dict):
            child = target.get(key)
            if not isinstance(child, dict):
                child = {}
                target[key] = child
            _merge_preferences(child, value)
        else:
            target[key] = value


def prepare_chrome_profile(profile_dir: Path) -> Path:
    """Write Chrome preferences for the dedicated profile, preserving others."""
    default_dir = Path(profile_dir).expanduser() / "Default"
    default_dir.mkdir(parents=True, exist_ok=True)
    prefs_path = default_dir / "Preferences"
    try:
        existing = json.loads(prefs_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        existing = {}
    if not isinstance(existing, dict):
        existing = {}
    _merge_preferences(existing, copy.deepcopy(_PROFILE_PREFERENCES))
    temp_path = default_dir / ".Preferences.wiretap.tmp"
    temp_path.write_text(
        json.dumps(existing, ensure_ascii=False, separators=(",", ":")),
        encoding="utf-8",
    )
    os.replace(temp_path, prefs_path)
    return prefs_path


def _default_chrome_paths() -> list[Path]:
    paths = [
        Path("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"),
        Path.home() / "Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    ]
    for name in (
        "google-chrome",
        "google-chrome-stable",
        "chromium",
        "chromium-browser",
    ):
        found = shutil.which(name)
        if found:
            paths.append(Path(found))
    return paths


def find_chrome(chrome_path: Path | None = None) -> Path | None:
    if chrome_path is not None:
        candidate = Path(chrome_path).expanduser()
        if not candidate.is_file():
            raise BrowserError(f"Chrome executable not found: {candidate}")
        return candidate
    for candidate in _default_chrome_paths():
        if candidate.is_file():
            return candidate
    return None


def build_chrome_args(
    chrome: Path,
    profile_dir: Path,
    host: str,
    port: int,
) -> list[str]:
    return [
        str(chrome),
        f"--user-data-dir={Path(profile_dir).expanduser()}",
        f"--proxy-server=http://{host}:{port}",
        "--proxy-bypass-list=<-loopback>",
        # The dedicated profile only talks through our local MITM proxy. This
        # makes HTTPS interception work out of the box without touching the
        # macOS keychain. Run `python3 main.py --setup-ca` if you want normal
        # certificate trust in other apps.
        "--ignore-certificate-errors",
        "--no-first-run",
        "--no-default-browser-check",
        "--disable-search-engine-choice-screen",
        # Reduce Chrome's own background chatter so the intercept loop mostly
        # sees pages the user actually visits.
        "--disable-background-networking",
        "--disable-component-update",
        "--disable-component-extensions-with-background-pages",
        "--disable-sync",
        "--disable-default-apps",
        "--disable-domain-reliability",
        "--disable-client-side-phishing-detection",
        "--disable-breakpad",
        "--disable-crash-reporter",
        "--disable-translate",
        "--disable-preconnect",
        "--dns-prefetch-disable",
        "--no-pings",
        "--no-service-autorun",
        "--metrics-recording-only",
        "--hide-crash-restore-bubble",
        (
            "--disable-features=NetworkTimeServiceQuerying,OptimizationHints,"
            "OptimizationGuideModelDownloading,Translate,"
            "InterestFeedContentSuggestions,AutofillServerCommunication,"
            "MediaRouter,CertificateTransparencyComponentUpdater"
        ),
        # Dedicated browser profile: avoid sharing the login keychain and the
        # keychain prompts that come with it.
        "--use-mock-keychain",
        "about:blank",
    ]


def launch_chrome(
    profile_dir: Path,
    host: str,
    port: int,
    chrome_path: Path | None = None,
) -> subprocess.Popen[bytes]:
    if sys.platform != "darwin":
        raise BrowserError("automatic Chrome launch is only supported on macOS")
    chrome = find_chrome(chrome_path)
    if chrome is None:
        raise BrowserError(
            "Google Chrome was not found in /Applications. "
            "Install Chrome or pass --chrome-path /path/to/Chrome."
        )
    profile_dir = Path(profile_dir).expanduser()
    try:
        prepare_chrome_profile(profile_dir)
    except OSError as exc:
        raise BrowserError(f"could not prepare Chrome profile: {exc}") from exc
    args = build_chrome_args(chrome, profile_dir, host, port)
    try:
        return subprocess.Popen(
            args,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
        )
    except OSError as exc:
        raise BrowserError(f"could not launch Chrome: {exc}") from exc


def close_chrome(process: subprocess.Popen[bytes] | None, timeout: float = 5.0) -> None:
    if process is None:
        return
    if process.poll() is not None:
        return
    sig = signal.SIGTERM
    try:
        pgid = os.getpgid(process.pid)
    except (ProcessLookupError, PermissionError):
        pgid = None

    def _signal(signum: int) -> None:
        try:
            if pgid is not None:
                os.killpg(pgid, signum)
            else:
                process.send_signal(signum)
        except (ProcessLookupError, PermissionError, OSError):
            pass

    _signal(sig)
    try:
        process.wait(timeout=timeout)
    except subprocess.TimeoutExpired:
        _signal(signal.SIGKILL)
        try:
            process.wait(timeout=2.0)
        except subprocess.TimeoutExpired:
            pass
