from __future__ import annotations

import json
from pathlib import Path

import pytest

from wiretap.browser import (
    BrowserError,
    build_chrome_args,
    find_chrome,
    prepare_chrome_profile,
)


def test_build_chrome_args_has_dedicated_profile_and_proxy(tmp_path: Path) -> None:
    chrome = Path("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome")
    profile = tmp_path / "profile"
    args = build_chrome_args(chrome, profile, "127.0.0.1", 8080)
    assert args[0] == str(chrome)
    assert f"--user-data-dir={profile}" in args
    assert "--proxy-server=http://127.0.0.1:8080" in args
    assert "--proxy-bypass-list=<-loopback>" in args
    assert "--ignore-certificate-errors" in args
    assert "--disable-background-networking" in args
    assert "--disable-preconnect" in args
    assert "--dns-prefetch-disable" in args
    assert "--disable-search-engine-choice-screen" in args
    assert "--use-mock-keychain" in args
    assert any(
        arg.startswith("--disable-features=")
        and "NetworkTimeServiceQuerying" in arg
        and "OptimizationHints" in arg
        for arg in args
    )
    assert "--no-first-run" in args
    assert args[-1] == "about:blank"


def test_prepare_chrome_profile_merges_preferences(tmp_path: Path) -> None:
    profile = tmp_path / "profile"
    default_dir = profile / "Default"
    default_dir.mkdir(parents=True)
    prefs_path = default_dir / "Preferences"
    prefs_path.write_text(
        json.dumps(
            {
                "search": {"suggest_enabled": True, "keep_me": 1},
                "unrelated": {"setting": "kept"},
            }
        ),
        encoding="utf-8",
    )

    result = prepare_chrome_profile(profile)
    assert result == prefs_path
    data = json.loads(prefs_path.read_text(encoding="utf-8"))
    assert data["search"]["suggest_enabled"] is False
    assert data["search"]["keep_me"] == 1
    assert data["unrelated"] == {"setting": "kept"}
    assert data["session"]["restore_on_startup"] == 4
    assert data["session"]["startup_urls"] == ["about:blank"]
    assert data["homepage"] == "about:blank"
    assert data["homepage_is_newtabpage"] is False
    assert data["ntp"]["num_personal_suggestions"] == 0
    assert data["translate"]["enabled"] is False


def test_prepare_chrome_profile_handles_missing_or_corrupt_prefs(
    tmp_path: Path,
) -> None:
    profile = tmp_path / "profile"
    default_dir = profile / "Default"
    default_dir.mkdir(parents=True)
    (default_dir / "Preferences").write_text("{not json", encoding="utf-8")

    prepare_chrome_profile(profile)
    data = json.loads((default_dir / "Preferences").read_text(encoding="utf-8"))
    assert data["search"]["suggest_enabled"] is False
    assert data["homepage"] == "about:blank"


def test_find_chrome_missing_explicit_path_raises(tmp_path: Path) -> None:
    with pytest.raises(BrowserError):
        find_chrome(tmp_path / "does-not-exist")
