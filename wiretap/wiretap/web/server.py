"""Local web console for Wiretap: a small JSON API over the FlowStore plus
the single-page black + orange front end.

The proxy keeps running in its own thread (see proxy/runner.py); this Flask
app is the only consumer of the flow store and talks to the proxy exclusively
through ProxyRunner.resume_flow / drop_flow, which schedule work onto the
proxy event loop.
"""

from __future__ import annotations

import logging
import time
from typing import Any

from flask import Flask, jsonify, render_template, request

from ..config import Config
from ..http_utils import (
    ValidationError,
    parse_headers,
    sync_host_header,
    validate_request,
)
from ..models import PENDING_STATES, FlowRecord, RequestModel
from ..state import FlowStore
from ..storage import StorageError, save_flow

logger = logging.getLogger(__name__)


class ApiError(Exception):
    """An error that is returned to the browser as JSON."""

    def __init__(self, message: str, status: int = 400, **extra: Any) -> None:
        super().__init__(message)
        self.message = message
        self.status = status
        self.extra = extra


# -- serialisation ---------------------------------------------------------


def _body_fields(body: bytes) -> dict[str, Any]:
    try:
        text: str | None = body.decode("utf-8")
    except UnicodeDecodeError:
        text = None
    return {
        "body_text": text,
        "body_size": len(body),
        "body_binary": text is None,
    }


def _request_json(model: RequestModel) -> dict[str, Any]:
    return {
        "method": model.method,
        "url": model.url,
        "headers": [[name, value] for name, value in model.headers],
        **_body_fields(model.body),
    }


def _response_json(record: FlowRecord) -> dict[str, Any] | None:
    response = record.response
    if response is None:
        return None
    return {
        "status_code": response.status_code,
        "reason": response.reason,
        "headers": [[name, value] for name, value in response.headers],
        **_body_fields(response.body),
    }


def _summary(record: FlowRecord, auto_forward: float) -> dict[str, Any]:
    pending = record.state in PENDING_STATES
    auto_forward_at = None
    if pending and auto_forward > 0:
        auto_forward_at = record.created_at + auto_forward
    return {
        "id": record.id,
        "sequence": record.sequence,
        "state": record.state.value,
        "pending": pending,
        "modified": record.modified,
        "method": record.request.method,
        "url": record.request.url,
        "status_code": record.response.status_code if record.response else None,
        "reason": record.response.reason if record.response else None,
        "error": record.error,
        "created_at": record.created_at,
        "updated_at": record.updated_at,
        "auto_forward_at": auto_forward_at,
    }


def _detail(record: FlowRecord, auto_forward: float) -> dict[str, Any]:
    return {
        **_summary(record, auto_forward),
        "request": _request_json(record.request),
        "original": _request_json(record.original_request),
        "response": _response_json(record),
    }


# -- request editing -------------------------------------------------------


def _edited_request(record: FlowRecord, payload: dict[str, Any]) -> RequestModel:
    """Build a candidate request from the edit payload without storing it."""
    base = record.request
    candidate = base.clone()
    errors: list[str] = []
    if payload.get("method") is not None:
        candidate.method = str(payload["method"]).strip()
    if payload.get("url") is not None:
        candidate.url = str(payload["url"]).strip()
    if payload.get("headers_text") is not None:
        try:
            candidate.headers = parse_headers(str(payload["headers_text"]))
        except ValidationError as exc:
            # Keep the old headers so the remaining fields still get validated.
            errors.extend(exc.errors)
    if payload.get("body_text") is not None:
        if base.is_binary_body:
            errors.append(
                "This body is binary and cannot be edited as text; leave it as is."
            )
        else:
            candidate.body = str(payload["body_text"]).encode("utf-8")
    try:
        validate_request(candidate)
    except ValidationError as exc:
        errors.extend(exc.errors)
    if errors:
        raise ValidationError(errors)
    if candidate.url != base.url:
        sync_host_header(candidate)
    return candidate


# -- app factory -----------------------------------------------------------


def create_app(
    config: Config, store: FlowStore, runner: Any, *, browser_started: bool = True
) -> Flask:
    app = Flask(__name__, static_folder="static", template_folder="templates")
    app.json.sort_keys = False

    def _auto_forward() -> float:
        return float(config.auto_forward or 0.0)

    def _detail_for(record: FlowRecord) -> dict[str, Any]:
        return _detail(record, _auto_forward())

    def _boot() -> dict[str, Any]:
        return {
            "proxy_url": config.proxy_url,
            "auto_forward": _auto_forward(),
            "response_timeout": float(config.response_timeout),
            "intercept_all": bool(config.intercept_all),
            "browser_launched": bool(browser_started),
        }

    def _load(flow_id: str) -> FlowRecord:
        record = store.get(flow_id)
        if record is None:
            raise ApiError("That flow no longer exists.", 404)
        return record

    def _payload() -> dict[str, Any]:
        data = request.get_json(silent=True)
        return data if isinstance(data, dict) else {}

    def _apply_edits(record: FlowRecord, payload: dict[str, Any]) -> FlowRecord:
        if not payload:
            return record
        if record.state not in PENDING_STATES:
            raise ApiError(
                "This request has already been sent or dropped, so it can no "
                "longer be changed.",
                409,
                flow=_detail_for(record),
            )
        try:
            candidate = _edited_request(record, payload)
        except ValidationError as exc:
            raise ApiError(
                "That request is not valid yet.", 422, errors=exc.errors
            ) from exc
        if candidate == record.request:
            return record
        updated = store.update_request(record.id, candidate)
        if updated is None:
            fresh = store.get(record.id)
            raise ApiError(
                "This request can no longer be changed.",
                409,
                flow=_detail_for(fresh) if fresh is not None else None,
            )
        return updated

    # -- pages -------------------------------------------------------------

    @app.get("/")
    def index() -> str:
        return render_template("index.html", boot=_boot())

    # -- reading -----------------------------------------------------------

    @app.get("/api/flows")
    def list_flows() -> Any:
        auto_forward = _auto_forward()
        flows = store.all_flows()
        pending = sum(1 for record in flows if record.state in PENDING_STATES)
        return jsonify(
            {
                "flows": [_summary(record, auto_forward) for record in flows],
                "pending": pending,
                "total": len(flows),
                "proxy_alive": bool(runner.is_alive),
                "proxy_error": runner.error,
                "server_time": time.time(),
            }
        )

    @app.get("/api/flows/<flow_id>")
    def get_flow(flow_id: str) -> Any:
        return jsonify({"flow": _detail_for(_load(flow_id)), "server_time": time.time()})

    # -- actions -----------------------------------------------------------

    @app.post("/api/flows/<flow_id>/request")
    def edit_flow(flow_id: str) -> Any:
        record = _apply_edits(_load(flow_id), _payload())
        return jsonify({"flow": _detail_for(record)})

    @app.post("/api/flows/<flow_id>/resend")
    def resend_flow(flow_id: str) -> Any:
        record = _apply_edits(_load(flow_id), _payload())
        if record.state not in PENDING_STATES:
            raise ApiError(
                "This request was already sent or dropped.", 409,
                flow=_detail_for(record),
            )
        sending = store.mark_sending(flow_id)
        if sending is None:
            fresh = store.get(flow_id)
            raise ApiError(
                "This request was already sent or dropped.", 409,
                flow=_detail_for(fresh) if fresh is not None else None,
            )
        runner.resume_flow(flow_id, sending.request)
        fresh = store.get(flow_id) or sending
        return jsonify({"flow": _detail_for(fresh)}), 202

    @app.post("/api/flows/<flow_id>/drop")
    def drop_flow(flow_id: str) -> Any:
        record = _load(flow_id)
        claimed = store.mark_dropped(flow_id)
        if claimed is None:
            raise ApiError(
                "Only a waiting request can be dropped.", 409,
                flow=_detail_for(record),
            )
        runner.drop_flow(flow_id)
        return jsonify({"flow": _detail_for(claimed)})

    @app.post("/api/flows/<flow_id>/save")
    def save_flow_route(flow_id: str) -> Any:
        record = _apply_edits(_load(flow_id), _payload())
        try:
            path = save_flow(record, config.sessions_dir)
        except StorageError as exc:
            raise ApiError(str(exc), 500) from exc
        return jsonify({"path": str(path), "flow": _detail_for(record)})

    # -- errors ------------------------------------------------------------

    @app.errorhandler(ApiError)
    def handle_api_error(exc: ApiError) -> Any:
        body: dict[str, Any] = {"error": exc.message}
        body.update(exc.extra)
        return jsonify(body), exc.status

    @app.errorhandler(404)
    def handle_not_found(_exc: Any) -> Any:
        if request.path.startswith("/api/"):
            return jsonify({"error": "Not found."}), 404
        return render_template("index.html", boot=_boot()), 404

    @app.errorhandler(405)
    def handle_not_allowed(_exc: Any) -> Any:
        return jsonify({"error": "Method not allowed."}), 405

    return app
