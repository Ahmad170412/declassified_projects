"""Detached replay of a saved request using httpx.

The interactive workflow resends intercepted flows through mitmproxy itself
(preserving the original connection/TLS state). This module is for replaying a
request saved to JSON later, independent of any browser or proxy session.
"""

from __future__ import annotations

import httpx

from .models import RequestModel, ResponseModel

_HOP_BY_HOP_HEADERS = {
    "connection",
    "keep-alive",
    "proxy-authenticate",
    "proxy-authorization",
    "proxy-connection",
    "te",
    "trailer",
    "trailers",
    "transfer-encoding",
    "upgrade",
    # Recalculated by httpx from the target URL / request body.
    "host",
    "content-length",
    # Saved bodies are stored decoded (e.g. gzip is decompressed), so the
    # original Content-Encoding header no longer describes the bytes we send.
    "content-encoding",
}


class ReplayError(RuntimeError):
    pass


def build_headers(request: RequestModel) -> list[tuple[str, str]]:
    return [
        (name, value)
        for name, value in request.headers
        if name.lower() not in _HOP_BY_HOP_HEADERS
    ]


def replay_request(
    request: RequestModel,
    *,
    timeout: float = 30.0,
    verify: bool = True,
) -> ResponseModel:
    """Send a saved request directly to its target and return the response."""
    try:
        headers = build_headers(request)
        content = request.body if request.body else None
        with httpx.Client(
            verify=verify, timeout=timeout, follow_redirects=False, trust_env=False
        ) as client:
            response = client.request(
                request.method,
                request.url,
                headers=headers,
                content=content,
            )
        return ResponseModel(
            status_code=response.status_code,
            reason=response.reason_phrase or "",
            headers=list(response.headers.multi_items()),
            body=response.content,
        )
    except Exception as exc:
        raise ReplayError(f"{type(exc).__name__}: {exc}") from exc
