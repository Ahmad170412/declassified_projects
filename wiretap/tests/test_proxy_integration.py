from __future__ import annotations

import http.client
import json
import queue
import ssl
import threading
import time
from pathlib import Path
from types import SimpleNamespace

import httpx
import pytest
from conftest import free_port

from wiretap.config import Config
from wiretap.filters import is_chrome_noise_url
from wiretap.models import FlowState
from wiretap.proxy.addon import InterceptAddon
from wiretap.proxy.certs import ensure_ca
from wiretap.proxy.runner import ProxyRunner
from wiretap.state import FlowStore


@pytest.fixture
def proxy_factory(tmp_path: Path):
    runners: list[ProxyRunner] = []
    counter = {"n": 0}

    def make(
        *,
        ssl_insecure: bool = False,
        auto_forward: float = 0.0,
        response_timeout: float = 10.0,
        filter_noise: bool = True,
    ):
        counter["n"] += 1
        base = tmp_path / f"proxy-{counter['n']}"
        config = Config(
            host="127.0.0.1",
            port=free_port(),
            confdir=base / "ca",
            sessions_dir=base / "sessions",
            logs_dir=base / "logs",
            chrome_profile_dir=base / "chrome",
            no_browser=True,
            ssl_insecure=ssl_insecure,
            auto_forward=auto_forward,
            response_timeout=response_timeout,
        )
        config.ensure_dirs()
        ensure_ca(config.confdir)
        store = FlowStore()
        incoming: queue.Queue[str] = queue.Queue()
        addon = InterceptAddon(
            store, incoming, auto_forward=auto_forward, filter_noise=filter_noise
        )
        runner = ProxyRunner(config, addon)
        runner.start()
        runners.append(runner)
        return SimpleNamespace(
            config=config,
            store=store,
            incoming=incoming,
            addon=addon,
            runner=runner,
        )

    yield make

    for runner in reversed(runners):
        runner.stop()


def _send_via_proxy(
    proxy_port: int,
    url: str,
    *,
    method: str = "GET",
    body: bytes | None = None,
    headers: dict[str, str] | None = None,
    timeout: float = 10.0,
) -> SimpleNamespace:
    connection = http.client.HTTPConnection("127.0.0.1", proxy_port, timeout=timeout)
    try:
        connection.request(method, url, body=body, headers=headers or {})
        response = connection.getresponse()
        data = response.read()
        return SimpleNamespace(
            status=response.status,
            reason=response.reason,
            headers={key.lower(): value for key, value in response.getheaders()},
            body=data,
        )
    finally:
        connection.close()


def _spawn_request(
    proxy_port: int, url: str, **kwargs
) -> tuple[threading.Thread, dict]:
    result: dict = {}

    def run() -> None:
        try:
            result["response"] = _send_via_proxy(proxy_port, url, **kwargs)
        except Exception as exc:  # noqa: BLE001 - captured for assertions
            result["error"] = exc

    thread = threading.Thread(target=run, daemon=True)
    thread.start()
    return thread, result


def test_chrome_noise_filter_matches_only_background_urls() -> None:
    assert is_chrome_noise_url("https://clients2.google.com/time/1/current?x=1")
    assert is_chrome_noise_url("https://update.googleapis.com/service/update2/json")
    assert is_chrome_noise_url(
        "https://www.gstatic.com/ohttp_gateway/hpke_public_keys/v1/sbc_prod"
    )
    assert is_chrome_noise_url("https://example.com/favicon.ico?v=2")
    assert not is_chrome_noise_url("https://example.com/")
    assert not is_chrome_noise_url("https://www.google.com/search?q=test")


@pytest.mark.parametrize(
    "headers",
    [
        {"Sec-Fetch-Dest": "image", "Sec-Fetch-Mode": "no-cors"},
        {"Sec-Fetch-Dest": "script"},
        {"Sec-Fetch-Dest": "style"},
        {"Sec-Fetch-Dest": "document", "Sec-Purpose": "prefetch;prerender"},
    ],
)
def test_default_filter_auto_forwards_browser_noise(
    local_http_server, proxy_factory, headers
) -> None:
    proxy = proxy_factory()
    thread, result = _spawn_request(
        proxy.config.port,
        local_http_server.url + "/noise",
        headers=headers,
    )
    thread.join(timeout=5)
    assert not thread.is_alive(), "filtered request should not wait for the user"
    assert "error" not in result, result.get("error")
    assert result["response"].status == 200
    assert len(local_http_server.received) == 1
    assert proxy.store.count() == 0
    with pytest.raises(queue.Empty):
        proxy.incoming.get(timeout=0.2)


def test_intercept_all_disables_default_filter(
    local_http_server, proxy_factory
) -> None:
    proxy = proxy_factory(filter_noise=False)
    thread, result = _spawn_request(
        proxy.config.port,
        local_http_server.url + "/asset.js",
        headers={"Sec-Fetch-Dest": "script"},
    )
    flow_id = proxy.incoming.get(timeout=5)
    record = proxy.store.get(flow_id)
    assert record is not None
    assert proxy.store.mark_sending(flow_id) is not None
    proxy.runner.resume_flow(flow_id, record.request)
    thread.join(timeout=5)
    assert not thread.is_alive()
    assert "error" not in result, result.get("error")
    assert result["response"].status == 200


def test_intercept_modify_resend_http(local_http_server, proxy_factory) -> None:
    proxy = proxy_factory()
    target = local_http_server.url + "/original"
    thread, result = _spawn_request(proxy.config.port, target)

    flow_id = proxy.incoming.get(timeout=5)
    record = proxy.store.get(flow_id)
    assert record is not None
    assert record.state == FlowState.INTERCEPTED
    assert record.request.method == "GET"
    assert record.request.url == target
    assert record.request.get_header("host") == f"127.0.0.1:{local_http_server.port}"

    time.sleep(0.15)
    assert local_http_server.received == []
    assert thread.is_alive()

    edited = record.request.clone()
    edited.method = "POST"
    edited.url = local_http_server.url + "/modified"
    edited.set_header("X-Injected", "yes")
    edited.set_header("Content-Type", "application/json")
    edited.body = b'{"hello": "world"}'
    updated = proxy.store.update_request(flow_id, edited)
    assert updated is not None
    assert updated.state == FlowState.MODIFIED
    assert updated.modified

    assert proxy.store.mark_sending(flow_id) is not None
    proxy.runner.resume_flow(flow_id, updated.request)

    thread.join(timeout=10)
    assert not thread.is_alive()
    assert "error" not in result, result.get("error")
    response = result["response"]
    assert response.status == 200
    payload = json.loads(response.body)
    assert payload == {
        "ok": True,
        "method": "POST",
        "path": "/modified",
        "body": '{"hello": "world"}',
    }
    assert response.headers.get("x-upstream") == "yes"

    assert len(local_http_server.received) == 1
    received = local_http_server.received[0]
    assert received["method"] == "POST"
    assert received["path"] == "/modified"
    assert received["headers"]["x-injected"] == "yes"
    assert received["headers"]["content-type"] == "application/json"
    assert received["headers"]["content-length"] == str(len(b'{"hello": "world"}'))
    assert received["body"] == b'{"hello": "world"}'

    final = proxy.store.wait_for_completion(flow_id, 5)
    assert final is not None
    assert final.state == FlowState.RESPONDED
    assert final.response is not None
    assert final.response.status_code == 200
    assert final.response.body == response.body
    assert final.original_request.method == "GET"


def test_drop_never_reaches_upstream(local_http_server, proxy_factory) -> None:
    proxy = proxy_factory()
    thread, result = _spawn_request(
        proxy.config.port, local_http_server.url + "/dropme"
    )

    flow_id = proxy.incoming.get(timeout=5)
    assert proxy.store.get(flow_id) is not None
    assert proxy.store.mark_dropped(flow_id) is not None
    proxy.runner.drop_flow(flow_id)

    thread.join(timeout=10)
    assert not thread.is_alive()
    assert "error" in result
    assert "response" not in result
    time.sleep(0.1)
    assert local_http_server.received == []
    assert proxy.store.state(flow_id) == FlowState.DROPPED


def test_auto_forward_after_timeout(local_http_server, proxy_factory) -> None:
    proxy = proxy_factory(auto_forward=0.5)
    started = time.monotonic()
    thread, result = _spawn_request(proxy.config.port, local_http_server.url + "/auto")

    flow_id = proxy.incoming.get(timeout=5)
    assert proxy.store.state(flow_id) == FlowState.INTERCEPTED
    thread.join(timeout=10)
    elapsed = time.monotonic() - started
    assert not thread.is_alive()
    assert "error" not in result, result.get("error")
    assert result["response"].status == 200
    assert elapsed >= 0.35

    final = proxy.store.wait_for_completion(flow_id, 5)
    assert final is not None
    assert final.state == FlowState.RESPONDED
    assert len(local_http_server.received) == 1
    assert local_http_server.received[0]["path"] == "/auto"


def test_intercept_modify_resend_https(local_https_server, proxy_factory) -> None:
    proxy = proxy_factory(ssl_insecure=True)
    ca_cert = ensure_ca(proxy.config.confdir)
    verify_context = ssl.create_default_context(cafile=str(ca_cert))
    target = local_https_server.url + "/secure"
    result: dict = {}

    def run() -> None:
        try:
            with httpx.Client(
                proxy=proxy.config.proxy_url,
                verify=verify_context,
                timeout=10.0,
                trust_env=False,
            ) as client:
                response = client.get(target, headers={"X-Client": "yes"})
                result["response"] = response
        except Exception as exc:  # noqa: BLE001
            result["error"] = exc

    thread = threading.Thread(target=run, daemon=True)
    thread.start()

    flow_id = proxy.incoming.get(timeout=10)
    record = proxy.store.get(flow_id)
    assert record is not None
    assert record.request.url == target
    assert record.request.get_header("x-client") == "yes"

    edited = record.request.clone()
    edited.method = "POST"
    edited.set_header("X-Injected", "tls")
    edited.set_header("Content-Type", "text/plain")
    edited.body = b"secret-body"
    updated = proxy.store.update_request(flow_id, edited)
    assert updated is not None
    proxy.store.mark_sending(flow_id)
    proxy.runner.resume_flow(flow_id, updated.request)

    thread.join(timeout=10)
    assert not thread.is_alive()
    assert "error" not in result, result.get("error")
    response = result["response"]
    assert response.status_code == 200
    payload = response.json()
    assert payload == {
        "ok": True,
        "method": "POST",
        "path": "/secure",
        "body": "secret-body",
    }

    assert len(local_https_server.received) == 1
    received = local_https_server.received[0]
    assert received["method"] == "POST"
    assert received["headers"]["x-injected"] == "tls"
    assert received["headers"]["x-client"] == "yes"
    assert received["body"] == b"secret-body"

    final = proxy.store.wait_for_completion(flow_id, 5)
    assert final is not None
    assert final.state == FlowState.RESPONDED
    assert final.response is not None
    assert final.response.status_code == 200
