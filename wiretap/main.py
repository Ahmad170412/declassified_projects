"""Wiretap entry point.

Run with:
    python3 main.py
"""

from __future__ import annotations

import importlib
import os
import sys
from pathlib import Path

REQUIRED_MODULES = ("mitmproxy", "flask", "rich", "httpx")


def _missing_modules() -> list[str]:
    missing: list[str] = []
    for module_name in REQUIRED_MODULES:
        try:
            importlib.import_module(module_name)
        except ImportError:
            missing.append(module_name)
    return missing


def _maybe_reexec_in_project_venv() -> None:
    """If started with the wrong Python, transparently switch to ./.venv."""
    if not _missing_modules():
        return
    if os.environ.get("WIRETAP_REEXEC") == "1":
        return
    project_root = Path(__file__).resolve().parent
    venv_dir = project_root / ".venv"
    venv_python = venv_dir / "bin" / "python3"
    if not venv_python.exists():
        return
    try:
        if Path(sys.prefix).resolve() == venv_dir.resolve():
            return
    except OSError:
        pass
    os.environ["WIRETAP_REEXEC"] = "1"
    os.execv(
        str(venv_python),
        [str(venv_python), str(Path(__file__).resolve()), *sys.argv[1:]],
    )


def main() -> int:
    _maybe_reexec_in_project_venv()

    missing = _missing_modules()
    if missing:
        print(
            "Missing required dependencies: " + ", ".join(missing) + "\n"
            "Install them first:\n"
            "    python3 -m venv .venv\n"
            "    source .venv/bin/activate\n"
            "    pip install -r requirements.txt",
            file=sys.stderr,
        )
        return 1

    try:
        from wiretap.cli import run
    except ImportError as exc:  # pragma: no cover - defensive
        print(f"Failed to import Wiretap: {exc}", file=sys.stderr)
        return 1

    return run()


if __name__ == "__main__":
    raise SystemExit(main())
