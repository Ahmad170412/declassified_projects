from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from wiretap.config import Config
from wiretap.models import FlowRecord, FlowState, RequestModel, ResponseModel
from wiretap.state import FlowStore
from wiretap.web.server import create_app


class FakeRunner:
    def __init__(self) -> None:
        self.is_alive = True
        self.error: str | None = None
        self.resume_calls: list[tuple[str, RequestModel]] = []
        self.drop_calls: list[str] = []

    def resume_flow(self, flow_id: str, request_model: RequestModel) -> None:
        self.resume_calls.append((flow_id, request_model.clone()))

    def drop_flow(self, flow_id: str) -> None:
        self.drop_calls.append(flow_id)


@pytest.fixture
def web(tmp_path: Path):
    config = Config(
        sessions_dir=tmp_path / "sessions",
        logs_dir=tmp_path / "logs",
        confdir=tmp_path / "ca",
        auto_forward=0.0,
    )
    config.ensure_dirs()
    store = FlowStore()
    runner = FakeRunner()
    app = create_app(config, store, runner)
    app.testing = True
    return app.test_client(), config, store, runner


def _intercept(store: FlowStore, flow_id: str = "flow-1", **overrides: Any) -> FlowRecord:
    request = RequestModel(
        method=overrides.get("method", "GET"),
        url=overrides.get("url", "https://api.example.test/v1/orders?id=7"),
        headers=overrides.get(
            "headers",
            [
                ("Host", "api.example.test"),
                ("Accept", "application/json"),
                ("X-Trace", "keep-me"),
            ],
        ),
        body=overrides.get("body", b""),
    )
    return store.add_intercepted(flow_id, request)


def _post(client, url: str, payload: dict | None = None):
    return client.post(url, json=payload if payload is not None else {})


# -- page ------------------------------------------------------------------


def test_index_renders_console_page(web) -> None:
    client, config, _store, _runner = web
    response = client.get("/")
    assert response.status_code == 200
    html = response.get_data(as_text=True)
    assert "wiretap" in html
    assert 'id="boot"' in html
    assert "app.css" in html and "app.js" in html
    assert config.proxy_url in html


def test_unknown_api_route_returns_json_404(web) -> None:
    client, *_ = web
    response = client.get("/api/nope")
    assert response.status_code == 404
    assert response.get_json()["error"]


# -- reading ---------------------------------------------------------------


def test_flow_list_and_detail(web) -> None:
    client, _config, store, _runner = web
    record = _intercept(store, body=b'{"a":1}', method="POST")

    listing = client.get("/api/flows").get_json()
    assert listing["total"] == 1
    assert listing["pending"] == 1
    assert listing["proxy_alive"] is True
    summary = listing["flows"][0]
    assert summary["id"] == record.id
    assert summary["sequence"] == 1
    assert summary["state"] == "intercepted"
    assert summary["pending"] is True
    assert summary["modified"] is False
    assert summary["method"] == "POST"
    assert summary["status_code"] is None

    detail = client.get(f"/api/flows/{record.id}").get_json()["flow"]
    assert detail["request"]["method"] == "POST"
    assert detail["request"]["url"] == "https://api.example.test/v1/orders?id=7"
    assert detail["request"]["headers"][0] == ["Host", "api.example.test"]
    assert detail["request"]["body_text"] == '{"a":1}'
    assert detail["request"]["body_binary"] is False
    assert detail["request"]["body_size"] == 7
    assert detail["response"] is None
    assert detail["original"] == detail["request"]


def test_unknown_flow_is_json_404(web) -> None:
    client, *_ = web
    for method, url in (
        ("get", "/api/flows/missing"),
        ("post", "/api/flows/missing/resend"),
        ("post", "/api/flows/missing/request"),
        ("post", "/api/flows/missing/drop"),
        ("post", "/api/flows/missing/save"),
    ):
        response = getattr(client, method)(url, json={})
        assert response.status_code == 404
        assert "error" in response.get_json()


# -- editing ---------------------------------------------------------------


def test_edit_request_applies_and_syncs_host(web) -> None:
    client, _config, store, _runner = web
    record = _intercept(store)

    response = _post(
        client,
        f"/api/flows/{record.id}/request",
        {
            "method": "PUT",
            "url": "https://other.example.test:8443/v2/thing",
            "headers_text": "Host: stale.example\nContent-Type: application/json\nX-Dup: 1\nX-Dup: 2",
            "body_text": '{"hello": "world"}',
        },
    )
    assert response.status_code == 200
    flow = response.get_json()["flow"]
    assert flow["state"] == "modified"
    assert flow["modified"] is True
    assert flow["request"]["method"] == "PUT"
    assert flow["request"]["url"] == "https://other.example.test:8443/v2/thing"
    assert flow["request"]["headers"] == [
        ["Host", "other.example.test:8443"],
        ["Content-Type", "application/json"],
        ["X-Dup", "1"],
        ["X-Dup", "2"],
    ]
    assert flow["request"]["body_text"] == '{"hello": "world"}'
    # The original is kept untouched.
    assert flow["original"]["method"] == "GET"
    assert flow["original"]["url"] == "https://api.example.test/v1/orders?id=7"

    stored = store.get(record.id)
    assert stored is not None and stored.state == FlowState.MODIFIED
    assert stored.request.method == "PUT"


def test_edit_without_changes_leaves_flow_intercepted(web) -> None:
    client, _config, store, _runner = web
    record = _intercept(store)
    current = client.get(f"/api/flows/{record.id}").get_json()["flow"]["request"]
    headers_text = "\n".join(f"{name}: {value}" for name, value in current["headers"])
    response = _post(
        client,
        f"/api/flows/{record.id}/request",
        {
            "method": current["method"],
            "url": current["url"],
            "headers_text": headers_text,
            "body_text": "",
        },
    )
    assert response.status_code == 200
    flow = response.get_json()["flow"]
    assert flow["state"] == "intercepted"
    assert flow["modified"] is False


def test_edit_validation_errors_do_not_touch_store(web) -> None:
    client, _config, store, _runner = web
    record = _intercept(store)

    bad = _post(
        client,
        f"/api/flows/{record.id}/request",
        {
            "method": "BAD METHOD",
            "url": "ftp://example.test/file",
            "headers_text": "Host: example.test\nNot a header line\nBad Name: x",
            "body_text": "x",
        },
    )
    assert bad.status_code == 422
    body = bad.get_json()
    assert isinstance(body["errors"], list)
    joined = " | ".join(body["errors"])
    assert "method" in joined
    assert "scheme" in joined
    assert "line 2" in joined

    stored = store.get(record.id)
    assert stored is not None
    assert stored.state == FlowState.INTERCEPTED
    assert stored.request.method == "GET"


def test_binary_body_cannot_be_edited_as_text(web) -> None:
    client, _config, store, _runner = web
    record = _intercept(store, body=b"\xff\xfe\x00binary")

    detail = client.get(f"/api/flows/{record.id}").get_json()["flow"]
    assert detail["request"]["body_binary"] is True
    assert detail["request"]["body_text"] is None

    refused = _post(
        client, f"/api/flows/{record.id}/request", {"body_text": "replacement"}
    )
    assert refused.status_code == 422
    assert any("binary" in message for message in refused.get_json()["errors"])

    # Omitting body_text keeps the binary body while other fields still edit.
    ok = _post(
        client, f"/api/flows/{record.id}/request", {"method": "POST"}
    )
    assert ok.status_code == 200
    flow = ok.get_json()["flow"]
    assert flow["request"]["method"] == "POST"
    assert flow["request"]["body_binary"] is True
    assert flow["request"]["body_size"] == len(b"\xff\xfe\x00binary")


# -- actions ---------------------------------------------------------------


def test_resend_applies_edits_marks_sending_and_resumes(web) -> None:
    client, _config, store, runner = web
    record = _intercept(store)

    response = _post(
        client,
        f"/api/flows/{record.id}/resend",
        {
            "method": "POST",
            "url": "https://api.example.test/v1/orders?id=7",
            "headers_text": "Host: api.example.test\nX-Added: yes",
            "body_text": "payload",
        },
    )
    assert response.status_code == 202
    flow = response.get_json()["flow"]
    assert flow["state"] == "sending"
    assert flow["pending"] is False
    assert flow["request"]["method"] == "POST"

    assert len(runner.resume_calls) == 1
    flow_id, sent = runner.resume_calls[0]
    assert flow_id == record.id
    assert sent.method == "POST"
    assert sent.body == b"payload"

    # A second resend is refused and does not reach the proxy again.
    again = _post(client, f"/api/flows/{record.id}/resend")
    assert again.status_code == 409
    assert len(runner.resume_calls) == 1


def test_resend_rejects_invalid_edit_without_resuming(web) -> None:
    client, _config, store, runner = web
    record = _intercept(store)
    response = _post(
        client, f"/api/flows/{record.id}/resend", {"url": "not a url"}
    )
    assert response.status_code == 422
    assert runner.resume_calls == []
    stored = store.get(record.id)
    assert stored is not None and stored.state == FlowState.INTERCEPTED


def test_drop_only_for_pending_flows(web) -> None:
    client, _config, store, runner = web
    record = _intercept(store)

    response = _post(client, f"/api/flows/{record.id}/drop")
    assert response.status_code == 200
    assert response.get_json()["flow"]["state"] == "dropped"
    assert runner.drop_calls == [record.id]

    again = _post(client, f"/api/flows/{record.id}/drop")
    assert again.status_code == 409
    assert runner.drop_calls == [record.id]


def test_save_applies_edits_and_writes_session_json(web) -> None:
    client, config, store, _runner = web
    record = _intercept(store)
    response = _post(client, f"/api/flows/{record.id}/save", {"method": "DELETE"})
    assert response.status_code == 200
    payload = response.get_json()
    assert payload["flow"]["state"] == "modified"
    assert payload["flow"]["request"]["method"] == "DELETE"

    saved = Path(payload["path"])
    assert saved.exists()
    assert saved.parent == config.sessions_dir
    data = json.loads(saved.read_text(encoding="utf-8"))
    assert data["schema"] == "Wiretap.flow.v1"
    assert data["request"]["method"] == "DELETE"
    assert data["original_request"]["method"] == "GET"
    assert data["modified"] is True


def test_completed_flow_is_read_only_but_saveable(web) -> None:
    client, _config, store, runner = web
    record = _intercept(store)
    store.mark_sending(record.id)
    store.set_response(
        record.id,
        ResponseModel(
            status_code=201,
            reason="Created",
            headers=[("Content-Type", "application/json")],
            body=b'{"id": 9}',
        ),
    )

    detail = client.get(f"/api/flows/{record.id}").get_json()["flow"]
    assert detail["state"] == "responded"
    assert detail["pending"] is False
    assert detail["status_code"] == 201
    assert detail["response"]["status_code"] == 201
    assert detail["response"]["reason"] == "Created"
    assert detail["response"]["body_text"] == '{"id": 9}'

    assert _post(client, f"/api/flows/{record.id}/resend").status_code == 409
    assert _post(client, f"/api/flows/{record.id}/drop").status_code == 409
    assert (
        _post(client, f"/api/flows/{record.id}/request", {"method": "PUT"}).status_code
        == 409
    )
    assert runner.resume_calls == [] and runner.drop_calls == []

    saved = _post(client, f"/api/flows/{record.id}/save")
    assert saved.status_code == 200
    assert json.loads(Path(saved.get_json()["path"]).read_text())["response"]["status_code"] == 201


def test_auto_forward_deadline_is_reported_for_pending_flows(tmp_path: Path) -> None:
    config = Config(
        sessions_dir=tmp_path / "sessions",
        logs_dir=tmp_path / "logs",
        confdir=tmp_path / "ca",
        auto_forward=3.0,
    )
    config.ensure_dirs()
    store = FlowStore()
    runner = FakeRunner()
    app = create_app(config, store, runner)
    app.testing = True
    client = app.test_client()

    record = _intercept(store)
    summary = client.get("/api/flows").get_json()["flows"][0]
    assert summary["auto_forward_at"] == pytest.approx(record.created_at + 3.0)

    store.set_response(
        record.id,
        ResponseModel(status_code=200, reason="OK", headers=[], body=b"ok"),
    )
    summary = client.get("/api/flows").get_json()["flows"][0]
    assert summary["auto_forward_at"] is None
    assert summary["status_code"] == 200
