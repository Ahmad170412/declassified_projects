"""Runtime configuration and default paths for Wiretap."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent


def _runtime_dir() -> Path:
    return PROJECT_ROOT / "runtime"


def _sessions_dir() -> Path:
    return _runtime_dir() / "sessions"


def _logs_dir() -> Path:
    return _runtime_dir() / "logs"


def _confdir() -> Path:
    return Path.home() / ".Wiretap" / "mitmproxy"


def _chrome_profile_dir() -> Path:
    return Path.home() / ".Wiretap" / "chrome-profile"


@dataclass
class Config:
    host: str = "127.0.0.1"
    port: int = 8080
    gui_host: str = "127.0.0.1"
    gui_port: int = 5000
    open_gui: bool = True
    confdir: Path = field(default_factory=_confdir)
    sessions_dir: Path = field(default_factory=_sessions_dir)
    logs_dir: Path = field(default_factory=_logs_dir)
    chrome_profile_dir: Path = field(default_factory=_chrome_profile_dir)
    chrome_path: Path | None = None
    no_browser: bool = False
    setup_ca: bool = False
    intercept_all: bool = False
    auto_forward: float = 0.0
    response_timeout: float = 30.0
    replay: Path | None = None
    replay_insecure: bool = False
    keep_browser: bool = False
    ssl_insecure: bool = False

    @property
    def proxy_url(self) -> str:
        return f"http://{self.host}:{self.port}"

    @property
    def gui_url(self) -> str:
        return f"http://{self.gui_host}:{self.gui_port}"

    def ensure_dirs(self) -> None:
        for path in (self.confdir, self.sessions_dir, self.logs_dir):
            path.mkdir(parents=True, exist_ok=True)
