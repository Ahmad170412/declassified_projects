from __future__ import annotations

from types import SimpleNamespace

import pytest
from mitmproxy.http import Request

from wiretap.http_utils import (
    ValidationError,
    apply_request_to_flow,
    format_headers,
    parse_headers,
    request_model_from_mitm,
    response_model_from_mitm,
    sync_host_header,
    validate_request,
)
from wiretap.models import RequestModel, ResponseModel


def _fake_flow(request: Request) -> SimpleNamespace:
    return SimpleNamespace(request=request)


def test_validate_request_accepts_good_request() -> None:
    validate_request(
        RequestModel(
            method="POST",
            url="https://example.com:8443/path?q=1",
            headers=[
                ("Host", "example.com:8443"),
                ("Content-Type", "application/json"),
            ],
            body=b"{}",
        )
    )


@pytest.mark.parametrize(
    "request_model, fragment",
    [
        (RequestModel(method="", url="http://example.com/"), "method"),
        (RequestModel(method="BAD METHOD", url="http://example.com/"), "token"),
        (RequestModel(method="GET", url="ftp://example.com/"), "scheme"),
        (RequestModel(method="GET", url="http:///no-host"), "host"),
        (RequestModel(method="GET", url="http://example.com:99999/"), "URL"),
        (RequestModel(method="GET", url="http://example.com/a b"), "whitespace"),
        (
            RequestModel(
                method="GET", url="http://example.com/", headers=[("Bad Header", "x")]
            ),
            "header name",
        ),
        (
            RequestModel(
                method="GET", url="http://example.com/", headers=[("X-A", "a\nb")]
            ),
            "control",
        ),
    ],
)
def test_validate_request_rejects_bad_values(
    request_model: RequestModel, fragment: str
) -> None:
    with pytest.raises(ValidationError) as excinfo:
        validate_request(request_model)
    assert fragment.lower() in str(excinfo.value).lower()


def test_parse_and_format_headers() -> None:
    text = "Host: example.com\n\nX-A: 1\nX-A: 2\n"
    headers = parse_headers(text)
    assert headers == [("Host", "example.com"), ("X-A", "1"), ("X-A", "2")]
    assert parse_headers(format_headers(headers)) == headers


def test_parse_headers_reports_all_errors() -> None:
    with pytest.raises(ValidationError) as excinfo:
        parse_headers("no colon here\nBad Name: x\nGood: y\nX: a\rb")
    assert len(excinfo.value.errors) == 3


def test_sync_host_header() -> None:
    request = RequestModel(url="https://example.com/a", headers=[("Host", "old")])
    sync_host_header(request)
    assert request.get_header("host") == "example.com"

    request.url = "http://example.com:8080/a"
    sync_host_header(request)
    assert request.get_header("host") == "example.com:8080"

    request.url = "http://[::1]:8081/a"
    sync_host_header(request)
    assert request.get_header("host") == "[::1]:8081"

    request2 = RequestModel(url="http://example.com/")
    sync_host_header(request2)
    assert request2.get_header("host") == "example.com"


def test_apply_request_changes_method_url_headers_and_body() -> None:
    request = Request.make(
        "GET",
        "http://example.com/original",
        headers={"Host": "example.com", "X-Keep": "1"},
    )
    flow = _fake_flow(request)
    original = request_model_from_mitm(request)
    edited = original.clone()
    edited.method = "POST"
    edited.url = "https://other.test:8443/new?x=1"
    sync_host_header(edited)
    edited.headers.append(("X-Multi", "a"))
    edited.headers.append(("X-Multi", "b"))
    edited.headers = [h for h in edited.headers if h[0].lower() != "x-keep"]
    edited.body = b'{"hello": "world"}'

    apply_request_to_flow(flow, edited)

    assert request.method == "POST"
    assert request.url == "https://other.test:8443/new?x=1"
    assert request.headers["host"] == "other.test:8443"
    assert request.headers.get_all("x-multi") == ["a", "b"]
    assert "x-keep" not in request.headers
    assert request.get_content() == b'{"hello": "world"}'
    assert request.headers["content-length"] == str(len(b'{"hello": "world"}'))


def test_apply_request_url_change_only_updates_host() -> None:
    request = Request.make(
        "GET", "http://example.com/old", headers={"Host": "example.com"}
    )
    flow = _fake_flow(request)
    original = request_model_from_mitm(request)
    edited = original.clone()
    edited.url = "http://other.test:8080/new"

    apply_request_to_flow(flow, edited)

    assert request.host == "other.test"
    assert request.headers["host"] == "other.test:8080"


def test_apply_request_respects_gzip_content_encoding() -> None:
    request = Request.make("POST", "http://example.com/", b"")
    request.headers["content-encoding"] = "gzip"
    request.set_content(b"hello")
    flow = _fake_flow(request)
    original = request_model_from_mitm(request)
    assert original.body == b"hello"

    edited = original.clone()
    edited.body = b"hello world"
    apply_request_to_flow(flow, edited)

    assert request.headers["content-encoding"] == "gzip"
    assert request.get_content() == b"hello world"
    assert request.raw_content != b"hello world"
    assert request.headers["content-length"] == str(len(request.raw_content))


def test_apply_request_removes_content_length_when_chunked() -> None:
    request = Request.make(
        "POST", "http://example.com/", b"abc", headers={"Transfer-Encoding": "chunked"}
    )
    flow = _fake_flow(request)
    original = request_model_from_mitm(request)
    edited = original.clone()
    edited.headers.append(("X-Test", "1"))
    apply_request_to_flow(flow, edited)
    assert "transfer-encoding" in request.headers
    assert "content-length" not in request.headers


def test_apply_request_unchanged_keeps_raw_body_bytes() -> None:
    request = Request.make("POST", "http://example.com/", b"\x00\xffraw")
    flow = _fake_flow(request)
    original = request_model_from_mitm(request)
    apply_request_to_flow(flow, original.clone())
    assert request.raw_content == b"\x00\xffraw"
    assert request.headers["content-length"] == "5"


def test_apply_request_reverts_previous_edit_to_original() -> None:
    request = Request.make("GET", "http://example.com/", headers={"Host": "example.com"})
    flow = _fake_flow(request)
    original = request_model_from_mitm(request)

    edited = original.clone()
    edited.headers.append(("X-Injected", "yes"))
    edited.body = b"changed"
    apply_request_to_flow(flow, edited)
    assert request.headers["x-injected"] == "yes"
    assert request.get_content() == b"changed"

    apply_request_to_flow(flow, original.clone())
    assert "x-injected" not in request.headers
    assert request.get_content() == b""


def test_response_model_from_mitm() -> None:
    from mitmproxy.http import Response

    response = Response.make(
        404,
        b"missing",
        headers={"Content-Type": "text/plain", "Set-Cookie": "a=1"},
    )
    model = response_model_from_mitm(response)
    assert isinstance(model, ResponseModel)
    assert model.status_code == 404
    assert model.body == b"missing"
    assert model.get_header("content-type") == "text/plain"
