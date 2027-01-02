from __future__ import annotations

import pytest

from wiretap.models import (
    FlowRecord,
    FlowState,
    RequestModel,
    ResponseModel,
    header_values,
    remove_header,
    set_header,
)


def test_request_roundtrip_preserves_order_duplicates_and_binary_body() -> None:
    request = RequestModel(
        method="POST",
        url="https://example.com/upload?x=1",
        headers=[("Host", "example.com"), ("X-Dup", "a"), ("X-Dup", "b")],
        body=b"\x00\x01\xffbinary",
    )
    restored = RequestModel.from_dict(request.to_dict())
    assert restored == request
    assert restored.headers == [("Host", "example.com"), ("X-Dup", "a"), ("X-Dup", "b")]
    assert restored.body == b"\x00\x01\xffbinary"
    assert restored.is_binary_body


def test_request_roundtrip_empty_body() -> None:
    request = RequestModel(method="GET", url="http://example.com/")
    restored = RequestModel.from_dict(request.to_dict())
    assert restored.body == b""
    assert restored.text_body == ""


def test_response_roundtrip() -> None:
    response = ResponseModel(
        status_code=201,
        reason="Created",
        headers=[
            ("Content-Type", "text/plain"),
            ("Set-Cookie", "a=1"),
            ("Set-Cookie", "b=2"),
        ],
        body=b"hello",
    )
    assert ResponseModel.from_dict(response.to_dict()) == response


def test_from_dict_rejects_bad_data() -> None:
    with pytest.raises(ValueError):
        RequestModel.from_dict(
            {"method": "GET", "url": "http://x", "body_base64": "!!!notbase64"}
        )
    with pytest.raises(ValueError):
        RequestModel.from_dict(
            {"method": "GET", "url": "http://x", "headers": [["only-one"]]}
        )
    with pytest.raises(ValueError):
        ResponseModel.from_dict({"status_code": "200"})


def test_header_helpers() -> None:
    headers = [("X-A", "1"), ("x-a", "2"), ("X-B", "3")]
    assert header_values(headers, "X-A") == ["1", "2"]
    assert set_header(headers, "x-a", "new") == [("x-a", "new"), ("X-B", "3")]
    assert set_header(headers, "X-C", "4") == [
        ("X-A", "1"),
        ("x-a", "2"),
        ("X-B", "3"),
        ("X-C", "4"),
    ]
    assert remove_header(headers, "x-a") == [("X-B", "3")]


def test_flow_record_modified_and_roundtrip() -> None:
    original = RequestModel(
        method="GET", url="http://example.com/", headers=[("Host", "example.com")]
    )
    record = FlowRecord(
        id="flow-1",
        sequence=1,
        state=FlowState.INTERCEPTED,
        original_request=original,
        request=original.clone(),
        response=ResponseModel(status_code=200, reason="OK", body=b"ok"),
    )
    assert not record.modified
    assert record.clone() == record
    assert FlowRecord.from_dict(record.to_dict()) == record

    record.request.set_header("X-Test", "1")
    record.state = FlowState.MODIFIED
    assert record.modified
    assert record.original_request.get_header("X-Test") is None
    clone = record.clone()
    clone.request.set_header("X-Test", "2")
    assert record.request.get_header("X-Test") == "1"


def test_flow_record_from_dict_rejects_unknown_state() -> None:
    raw = FlowRecord(
        id="x",
        sequence=1,
        state=FlowState.INTERCEPTED,
        original_request=RequestModel(url="http://x/"),
        request=RequestModel(url="http://x/"),
    ).to_dict()
    raw["state"] = "bogus"
    with pytest.raises(ValueError):
        FlowRecord.from_dict(raw)


def test_flow_record_from_dict_rejects_unknown_schema() -> None:
    raw = FlowRecord(
        id="x",
        sequence=1,
        state=FlowState.INTERCEPTED,
        original_request=RequestModel(url="http://x/"),
        request=RequestModel(url="http://x/"),
    ).to_dict()
    raw["schema"] = "Wiretap.flow.v2"
    with pytest.raises(ValueError):
        FlowRecord.from_dict(raw)
