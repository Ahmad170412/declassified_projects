from __future__ import annotations

import pytest

from wiretap.models import RequestModel
from wiretap.replay import ReplayError, build_headers, replay_request


def test_build_headers_filters_hop_by_hop_and_length() -> None:
    request = RequestModel(
        headers=[
            ("Host", "example.com"),
            ("Content-Length", "3"),
            ("Transfer-Encoding", "chunked"),
            ("Connection", "keep-alive"),
            ("Content-Encoding", "gzip"),
            ("X-Keep", "yes"),
            ("X-Dup", "1"),
            ("X-Dup", "2"),
        ]
    )
    assert build_headers(request) == [("X-Keep", "yes"), ("X-Dup", "1"), ("X-Dup", "2")]


def test_replay_get(local_http_server) -> None:
    request = RequestModel(
        method="GET",
        url=local_http_server.url + "/hello?x=1",
        headers=[("Host", "ignored"), ("X-Custom", "1"), ("Content-Length", "999")],
    )
    response = replay_request(request)
    assert response.status_code == 200
    assert response.reason == "OK"
    assert response.get_header("x-upstream") == "yes"
    assert b'"path": "/hello?x=1"' in response.body
    assert len(local_http_server.received) == 1
    received = local_http_server.received[0]
    assert received["method"] == "GET"
    assert received["headers"]["x-custom"] == "1"
    assert received["headers"]["host"] == f"127.0.0.1:{local_http_server.port}"


def test_replay_post_body_and_redirect_not_followed(local_http_server) -> None:
    request = RequestModel(
        method="POST",
        url=local_http_server.url + "/submit",
        headers=[("Content-Type", "application/json")],
        body=b'{"n":1}',
    )
    response = replay_request(request)
    assert response.status_code == 200
    received = local_http_server.received[-1]
    assert received["method"] == "POST"
    assert received["body"] == b'{"n":1}'
    assert received["headers"]["content-length"] == "7"

    redirect = replay_request(
        RequestModel(method="GET", url=local_http_server.url + "/redirect")
    )
    assert redirect.status_code == 302
    assert redirect.get_header("location") == "/target"
    assert len(local_http_server.received) == 2


def test_replay_connection_error_wrapped() -> None:
    request = RequestModel(method="GET", url="http://127.0.0.1:1/")
    with pytest.raises(ReplayError):
        replay_request(request, timeout=2.0)
