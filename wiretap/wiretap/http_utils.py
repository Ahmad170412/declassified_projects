"""HTTP model validation and safe translation to/from mitmproxy objects."""

from __future__ import annotations

import re
from typing import Any
from urllib.parse import urlsplit

from mitmproxy.http import Headers

from .models import RequestModel, ResponseModel

_TOKEN_RE = re.compile(r"^[!#$%&'*+\-.^_`|~0-9A-Za-z]+$")


class ValidationError(ValueError):
    """Raised when a user-edited HTTP request is invalid."""

    def __init__(self, errors: list[str] | str) -> None:
        self.errors = [errors] if isinstance(errors, str) else list(errors)
        super().__init__("; ".join(self.errors))


def _validate_method(method: str) -> str | None:
    if not isinstance(method, str) or not method:
        return "method must not be empty"
    if not _TOKEN_RE.match(method):
        return f"method is not a valid HTTP token: {method!r}"
    return None


def _validate_header_pair(name: str, value: str) -> str | None:
    if not isinstance(name, str) or not isinstance(value, str):
        return "header names and values must be strings"
    if not _TOKEN_RE.match(name):
        return f"invalid header name: {name!r}"
    if any(ch in value for ch in ("\r", "\n", "\x00")):
        return f"header {name!r} contains a forbidden control character"
    return None


def validate_request(request: RequestModel) -> None:
    """Validate all request fields, raising ValidationError on any problem."""
    errors: list[str] = []

    method_error = _validate_method(request.method)
    if method_error:
        errors.append(method_error)

    url = request.url
    if not isinstance(url, str) or not url:
        errors.append("URL must not be empty")
    else:
        if any(ch.isspace() for ch in url) or any(ord(ch) < 0x20 for ch in url):
            errors.append("URL must not contain whitespace or control characters")
        try:
            parsed = urlsplit(url)
            if parsed.scheme.lower() not in ("http", "https"):
                errors.append("URL scheme must be http or https")
            if not parsed.hostname:
                errors.append("URL must include a host")
            # Accessing .port validates its numeric range.
            _ = parsed.port
        except ValueError as exc:
            errors.append(f"invalid URL: {exc}")

    for name, value in request.headers:
        error = _validate_header_pair(name, value)
        if error:
            errors.append(error)

    if not isinstance(request.body, bytes):
        errors.append("body must be bytes")

    if errors:
        raise ValidationError(errors)


def parse_headers(text: str) -> list[tuple[str, str]]:
    """Parse ``Name: Value`` lines into header tuples.

    Blank lines are ignored. Raises ValidationError describing every bad line.
    """
    headers: list[tuple[str, str]] = []
    errors: list[str] = []
    for line_number, raw_line in enumerate(text.splitlines(), start=1):
        if not raw_line.strip():
            continue
        if ":" not in raw_line:
            errors.append(f"line {line_number}: missing ':' in header")
            continue
        raw_name, raw_value = raw_line.split(":", 1)
        name = raw_name.strip()
        value = raw_value.strip()
        error = _validate_header_pair(name, value)
        if error:
            errors.append(f"line {line_number}: {error}")
            continue
        headers.append((name, value))
    if errors:
        raise ValidationError(errors)
    return headers


def format_headers(headers: list[tuple[str, str]]) -> str:
    return "\n".join(f"{name}: {value}" for name, value in headers)


def sync_host_header(request: RequestModel) -> None:
    """Keep the Host header consistent after a URL edit."""
    parsed = urlsplit(request.url)
    host = parsed.hostname or ""
    if ":" in host and not host.startswith("["):
        host = f"[{host}]"
    default_port = 80 if parsed.scheme.lower() == "http" else 443
    if parsed.port is not None and parsed.port != default_port:
        host = f"{host}:{parsed.port}"
    if request.get_header("host") is not None:
        request.set_header("Host", host)
    else:
        request.headers.append(("Host", host))


def _normalize_content_headers(request: Any) -> None:
    """Make Content-Length / Transfer-Encoding consistent with the actual body."""
    headers = request.headers
    if "transfer-encoding" in headers:
        if "content-length" in headers:
            del headers["content-length"]
        return

    raw = request.raw_content or b""
    if raw:
        headers["content-length"] = str(len(raw))
    elif "content-length" in headers:
        headers["content-length"] = "0"


def apply_request_to_flow(flow: Any, model: RequestModel) -> None:
    """Apply an edited canonical request model to a paused mitmproxy flow."""
    validate_request(model)
    request = flow.request
    current = request_model_from_mitm(request)

    if model.method != current.method:
        request.method = model.method

    if model.url != current.url:
        request.url = model.url

    headers_changed = model.headers != current.headers
    if headers_changed:
        headers = Headers()
        for name, value in model.headers:
            headers.add(name, value)
        request.headers = headers

    body_changed = model.body != current.body
    if body_changed:
        request.set_content(model.body)

    if headers_changed or body_changed:
        _normalize_content_headers(request)


def request_model_from_mitm(request: Any) -> RequestModel:
    try:
        body = request.get_content(strict=False)
    except Exception:
        body = request.raw_content
    if body is None:
        body = b""
    headers = [
        (str(name), str(value)) for name, value in request.headers.items(multi=True)
    ]
    return RequestModel(
        method=str(request.method),
        url=str(request.url),
        headers=headers,
        body=bytes(body),
    )


def response_model_from_mitm(response: Any) -> ResponseModel:
    try:
        body = response.get_content(strict=False)
    except Exception:
        body = response.raw_content
    if body is None:
        body = b""
    headers = [
        (str(name), str(value)) for name, value in response.headers.items(multi=True)
    ]
    return ResponseModel(
        status_code=int(response.status_code),
        reason=str(response.reason or ""),
        headers=headers,
        body=bytes(body),
    )
