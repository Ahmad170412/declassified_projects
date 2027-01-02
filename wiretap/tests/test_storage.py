from __future__ import annotations

import json
from pathlib import Path

import pytest

from wiretap.models import FlowRecord, FlowState, RequestModel, ResponseModel
from wiretap.storage import StorageError, load_flow, save_flow


def _record(flow_id: str = "abc12345-0000-0000-0000-000000000000") -> FlowRecord:
    original = RequestModel(
        method="POST",
        url="https://example.com/api",
        headers=[("Host", "example.com"), ("Content-Type", "application/json")],
        body=b'{"a":1}',
    )
    edited = original.clone()
    edited.set_header("X-Test", "yes")
    return FlowRecord(
        id=flow_id,
        sequence=3,
        state=FlowState.RESPONDED,
        original_request=original,
        request=edited,
        response=ResponseModel(
            status_code=200,
            reason="OK",
            headers=[("Content-Type", "application/json")],
            body=b'{"ok":true}',
        ),
    )


def test_save_and_load_roundtrip(tmp_path: Path) -> None:
    record = _record()
    path = save_flow(record, tmp_path)
    assert path.exists()
    assert path.parent == tmp_path
    loaded = load_flow(path)
    assert loaded == record
    payload = json.loads(path.read_text(encoding="utf-8"))
    assert payload["schema"] == "Wiretap.flow.v1"
    assert payload["modified"] is True
    assert payload["request"]["headers"] == [
        ["Host", "example.com"],
        ["Content-Type", "application/json"],
        ["X-Test", "yes"],
    ]


def test_save_does_not_overwrite_and_leaves_no_temp_files(tmp_path: Path) -> None:
    record = _record()
    first = save_flow(record, tmp_path)
    second = save_flow(record, tmp_path)
    assert first != second
    assert load_flow(first) == record
    assert load_flow(second) == record
    assert not list(tmp_path.glob("*.tmp"))


def test_load_invalid_json_raises_storage_error(tmp_path: Path) -> None:
    path = tmp_path / "bad.json"
    path.write_text("{not json", encoding="utf-8")
    with pytest.raises(StorageError):
        load_flow(path)


def test_load_missing_file_raises_storage_error(tmp_path: Path) -> None:
    with pytest.raises(StorageError):
        load_flow(tmp_path / "missing.json")
