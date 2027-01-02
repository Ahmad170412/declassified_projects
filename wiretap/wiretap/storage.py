"""Crash-safe JSON persistence for intercepted flows."""

from __future__ import annotations

import json
import os
import tempfile
import time
from pathlib import Path

from .models import FlowRecord


class StorageError(RuntimeError):
    pass


def _atomic_write_text(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(
        prefix=f".{path.name}.", suffix=".tmp", dir=str(path.parent)
    )
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(content)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp_path, path)
        # Best-effort directory fsync so the rename survives a crash.
        try:
            dir_fd = os.open(str(path.parent), os.O_RDONLY)
            try:
                os.fsync(dir_fd)
            finally:
                os.close(dir_fd)
        except OSError:
            pass
    except Exception:
        try:
            tmp_path.unlink(missing_ok=True)
        except OSError:
            pass
        raise


def save_flow(record: FlowRecord, sessions_dir: Path) -> Path:
    """Atomically save a flow record to a new JSON file and return its path."""
    sessions_dir.mkdir(parents=True, exist_ok=True)
    timestamp = time.strftime("%Y%m%d-%H%M%S")
    short_id = record.id.replace("-", "")[:8] or "flow"
    base = f"flow-{timestamp}-{short_id}"
    path = sessions_dir / f"{base}.json"
    suffix = 1
    while path.exists():  # never overwrite an earlier save
        path = sessions_dir / f"{base}-{suffix}.json"
        suffix += 1
    payload = json.dumps(record.to_dict(), indent=2, sort_keys=False) + "\n"
    try:
        _atomic_write_text(path, payload)
    except OSError as exc:
        raise StorageError(f"could not save flow to {path}: {exc}") from exc
    return path


def load_flow(path: Path) -> FlowRecord:
    try:
        raw = Path(path).read_text(encoding="utf-8")
    except OSError as exc:
        raise StorageError(f"could not read {path}: {exc}") from exc
    try:
        data = json.loads(raw)
        return FlowRecord.from_dict(data)
    except (json.JSONDecodeError, ValueError, TypeError) as exc:
        raise StorageError(f"invalid flow file {path}: {exc}") from exc
