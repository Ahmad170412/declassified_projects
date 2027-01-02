"""Canonical data models for intercepted HTTP flows.

mitmproxy objects are converted to these models at the proxy boundary and
never leak into the UI, storage, or replay layers.
"""

from __future__ import annotations

import base64
import time
from dataclasses import dataclass, field
from enum import Enum
from typing import Any


class FlowState(str, Enum):
    INTERCEPTED = "intercepted"
    MODIFIED = "modified"
    SENDING = "sending"
    RESPONDED = "responded"
    DROPPED = "dropped"
    ERROR = "error"


PENDING_STATES = (FlowState.INTERCEPTED, FlowState.MODIFIED)
TERMINAL_STATES = {FlowState.RESPONDED, FlowState.DROPPED, FlowState.ERROR}


def header_values(headers: list[tuple[str, str]], name: str) -> list[str]:
    target = name.lower()
    return [value for key, value in headers if key.lower() == target]


def get_header(headers: list[tuple[str, str]], name: str) -> str | None:
    values = header_values(headers, name)
    return values[0] if values else None


def set_header(
    headers: list[tuple[str, str]], name: str, value: str
) -> list[tuple[str, str]]:
    """Replace all occurrences of a header with one value, preserving position."""
    target = name.lower()
    result: list[tuple[str, str]] = []
    replaced = False
    for key, existing_value in headers:
        if key.lower() == target:
            if not replaced:
                result.append((name, value))
                replaced = True
        else:
            result.append((key, existing_value))
    if not replaced:
        result.append((name, value))
    return result


def remove_header(headers: list[tuple[str, str]], name: str) -> list[tuple[str, str]]:
    target = name.lower()
    return [(key, value) for key, value in headers if key.lower() != target]


def _body_to_dict(body: bytes) -> dict[str, str]:
    return {"body_base64": base64.b64encode(body).decode("ascii")}


def _body_from_dict(data: dict[str, Any]) -> bytes:
    raw = data.get("body_base64", "")
    if not isinstance(raw, str):
        raise ValueError("body_base64 must be a string")
    return base64.b64decode(raw.encode("ascii"), validate=True)


def _headers_from_dict(data: dict[str, Any]) -> list[tuple[str, str]]:
    raw_headers = data.get("headers", [])
    if not isinstance(raw_headers, list):
        raise ValueError("headers must be a list")
    headers: list[tuple[str, str]] = []
    for entry in raw_headers:
        if not isinstance(entry, (list, tuple)) or len(entry) != 2:
            raise ValueError("each header must be a [name, value] pair")
        name, value = entry
        if not isinstance(name, str) or not isinstance(value, str):
            raise ValueError("header names and values must be strings")
        headers.append((name, value))
    return headers


@dataclass
class RequestModel:
    method: str = "GET"
    url: str = ""
    headers: list[tuple[str, str]] = field(default_factory=list)
    body: bytes = b""

    def get_header(self, name: str) -> str | None:
        return get_header(self.headers, name)

    def set_header(self, name: str, value: str) -> None:
        self.headers = set_header(self.headers, name, value)

    def remove_header(self, name: str) -> None:
        self.headers = remove_header(self.headers, name)

    @property
    def text_body(self) -> str | None:
        """Decoded UTF-8 body, or None if the body is binary / not valid UTF-8."""
        try:
            return self.body.decode("utf-8")
        except UnicodeDecodeError:
            return None

    @property
    def is_binary_body(self) -> bool:
        return bool(self.body) and self.text_body is None

    def clone(self) -> "RequestModel":
        return RequestModel(
            method=self.method,
            url=self.url,
            headers=list(self.headers),
            body=bytes(self.body),
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "method": self.method,
            "url": self.url,
            "headers": [[name, value] for name, value in self.headers],
            **_body_to_dict(self.body),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "RequestModel":
        method = data.get("method")
        url = data.get("url")
        if not isinstance(method, str) or not isinstance(url, str):
            raise ValueError("request method and url must be strings")
        return cls(
            method=method,
            url=url,
            headers=_headers_from_dict(data),
            body=_body_from_dict(data),
        )


@dataclass
class ResponseModel:
    status_code: int = 0
    reason: str = ""
    headers: list[tuple[str, str]] = field(default_factory=list)
    body: bytes = b""

    def get_header(self, name: str) -> str | None:
        return get_header(self.headers, name)

    @property
    def text_body(self) -> str | None:
        try:
            return self.body.decode("utf-8")
        except UnicodeDecodeError:
            return None

    @property
    def is_binary_body(self) -> bool:
        return bool(self.body) and self.text_body is None

    def clone(self) -> "ResponseModel":
        return ResponseModel(
            status_code=self.status_code,
            reason=self.reason,
            headers=list(self.headers),
            body=bytes(self.body),
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "status_code": self.status_code,
            "reason": self.reason,
            "headers": [[name, value] for name, value in self.headers],
            **_body_to_dict(self.body),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "ResponseModel":
        status_code = data.get("status_code")
        if not isinstance(status_code, int):
            raise ValueError("response status_code must be an integer")
        reason = data.get("reason", "")
        if not isinstance(reason, str):
            raise ValueError("response reason must be a string")
        return cls(
            status_code=status_code,
            reason=reason,
            headers=_headers_from_dict(data),
            body=_body_from_dict(data),
        )


@dataclass
class FlowRecord:
    id: str
    sequence: int
    state: FlowState
    original_request: RequestModel
    request: RequestModel
    response: ResponseModel | None = None
    error: str | None = None
    created_at: float = field(default_factory=time.time)
    updated_at: float = field(default_factory=time.time)

    @property
    def modified(self) -> bool:
        return self.request != self.original_request

    def clone(self) -> "FlowRecord":
        return FlowRecord(
            id=self.id,
            sequence=self.sequence,
            state=self.state,
            original_request=self.original_request.clone(),
            request=self.request.clone(),
            response=self.response.clone() if self.response is not None else None,
            error=self.error,
            created_at=self.created_at,
            updated_at=self.updated_at,
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema": "Wiretap.flow.v1",
            "id": self.id,
            "sequence": self.sequence,
            "state": self.state.value,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
            "modified": self.modified,
            "request": self.request.to_dict(),
            "original_request": self.original_request.to_dict(),
            "response": self.response.to_dict() if self.response is not None else None,
            "error": self.error,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "FlowRecord":
        if not isinstance(data, dict):
            raise ValueError("flow data must be an object")
        schema = data.get("schema")
        if schema is not None and schema != "Wiretap.flow.v1":
            raise ValueError(f"unsupported flow schema: {schema!r}")
        flow_id = data.get("id")
        if not isinstance(flow_id, str) or not flow_id:
            raise ValueError("flow id must be a non-empty string")
        try:
            state = FlowState(data.get("state", FlowState.INTERCEPTED.value))
        except ValueError as exc:
            raise ValueError(f"unknown flow state: {data.get('state')!r}") from exc
        request = RequestModel.from_dict(data.get("request", {}))
        original_raw = data.get("original_request", data.get("request", {}))
        original_request = RequestModel.from_dict(original_raw)
        response_raw = data.get("response")
        response = (
            ResponseModel.from_dict(response_raw) if response_raw is not None else None
        )
        sequence = data.get("sequence", 0)
        if not isinstance(sequence, int):
            sequence = 0
        created_at = data.get("created_at", time.time())
        updated_at = data.get("updated_at", created_at)
        return cls(
            id=flow_id,
            sequence=sequence,
            state=state,
            original_request=original_request,
            request=request,
            response=response,
            error=data.get("error") if isinstance(data.get("error"), str) else None,
            created_at=float(created_at)
            if isinstance(created_at, (int, float))
            else time.time(),
            updated_at=float(updated_at)
            if isinstance(updated_at, (int, float))
            else time.time(),
        )
