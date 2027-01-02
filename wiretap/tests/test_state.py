from __future__ import annotations

import threading
import time

from wiretap.models import FlowState, RequestModel, ResponseModel
from wiretap.state import FlowStore


def _req(url: str = "http://example.com/") -> RequestModel:
    return RequestModel(method="GET", url=url, headers=[("Host", "example.com")])


def test_add_and_update_request() -> None:
    store = FlowStore()
    record = store.add_intercepted("id-1", _req())
    assert record.sequence == 1
    assert record.state == FlowState.INTERCEPTED
    assert not record.modified

    edited = _req("http://example.com/changed")
    updated = store.update_request("id-1", edited)
    assert updated is not None
    assert updated.state == FlowState.MODIFIED
    assert updated.modified
    assert updated.original_request.url == "http://example.com/"

    reverted = store.update_request("id-1", updated.original_request.clone())
    assert reverted is not None
    assert reverted.state == FlowState.INTERCEPTED
    assert not reverted.modified


def test_sequences_increment() -> None:
    store = FlowStore()
    first = store.add_intercepted("a", _req())
    second = store.add_intercepted("b", _req())
    assert (first.sequence, second.sequence) == (1, 2)
    assert [flow.id for flow in store.all_flows()] == ["a", "b"]


def test_terminal_states_reject_request_updates() -> None:
    store = FlowStore()
    store.add_intercepted("id", _req())
    store.mark_dropped("id")
    assert store.update_request("id", _req("http://example.com/x")) is None
    assert store.mark_sending("id") is None
    assert store.mark_dropped("id") is None
    assert store.state("id") == FlowState.DROPPED


def test_set_response_and_error() -> None:
    store = FlowStore()
    store.add_intercepted("id", _req())
    store.mark_sending("id")
    response = ResponseModel(status_code=200, reason="OK", body=b"ok")
    record = store.set_response("id", response)
    assert record is not None
    assert record.state == FlowState.RESPONDED
    assert record.response == response

    store.add_intercepted("id-2", _req())
    store.mark_sending("id-2")
    errored = store.set_error("id-2", "boom")
    assert errored is not None
    assert errored.state == FlowState.ERROR
    assert errored.error == "boom"


def test_response_ignored_after_drop() -> None:
    store = FlowStore()
    store.add_intercepted("id", _req())
    store.mark_dropped("id")
    record = store.set_response("id", ResponseModel(status_code=200))
    assert record is not None
    assert record.state == FlowState.DROPPED
    assert record.response is None


def test_mark_auto_forwarded() -> None:
    store = FlowStore()
    store.add_intercepted("id", _req())
    record = store.mark_auto_forwarded("id")
    assert record is not None
    assert record.state == FlowState.SENDING
    assert store.update_request("id", _req("http://example.com/x")) is None


def test_wait_for_completion_returns_when_response_arrives() -> None:
    store = FlowStore()
    store.add_intercepted("id", _req())
    store.mark_sending("id")
    started = time.monotonic()
    result_box: list[object] = []

    def waiter() -> None:
        result_box.append(store.wait_for_completion("id", 5.0))

    thread = threading.Thread(target=waiter)
    thread.start()
    time.sleep(0.15)
    store.set_response("id", ResponseModel(status_code=204))
    thread.join(timeout=2)
    assert not thread.is_alive()
    elapsed = time.monotonic() - started
    assert elapsed < 2.0
    record = result_box[0]
    assert record.state == FlowState.RESPONDED  # type: ignore[union-attr]
    assert record.response.status_code == 204  # type: ignore[union-attr]


def test_wait_for_completion_timeout_returns_current_state() -> None:
    store = FlowStore()
    store.add_intercepted("id", _req())
    record = store.wait_for_completion("id", 0.05)
    assert record is not None
    assert record.state == FlowState.INTERCEPTED
