"""Browser-level dashboard tests using a real headless Chromium instance."""

import re
import shutil
import socketserver
import ssl
import subprocess
import threading
from collections.abc import Iterator
from pathlib import Path
from urllib.parse import urlsplit

import pytest
from werkzeug.serving import make_server


playwright_sync = pytest.importorskip("playwright.sync_api")
PROJECT_ROOT = Path(__file__).resolve().parents[1]


# Launches headless Chromium, skipping only when the Playwright package is present without its browser download
def launch_chromium(playwright):
    try:
        return playwright.chromium.launch(headless=True)
    except playwright_sync.Error as error:
        # Any other launch failure is a real problem and must fail rather than silently skip
        if "executable doesn't exist" not in str(error).casefold():
            raise
        pytest.skip("Chromium is not installed, run 'python -m playwright install chromium'")


@pytest.fixture
# Serves a local HTTP response through an HTTPS proxy with an untrusted certificate
def untrusted_https_proxy(tmp_path):
    openssl = shutil.which("openssl")
    if not openssl:
        pytest.skip("OpenSSL is needed to create the local proxy certificate")
    certificate = tmp_path / "proxy.crt"
    key = tmp_path / "proxy.key"
    subprocess.run([openssl, "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-keyout", str(key), "-out", str(certificate), "-days", "1", "-subj", "/CN=localhost"], check=True, capture_output=True, timeout=30)
    tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    tls.load_cert_chain(certificate, key)
    requests = []

    class ProxyHandler(socketserver.BaseRequestHandler):
        # Replies locally without connecting to the requested destination
        def handle(self):
            self.request.settimeout(5)
            try:
                with tls.wrap_socket(self.request, server_side=True) as connection:
                    request = b""
                    while b"\r\n\r\n" not in request:
                        chunk = connection.recv(4096)
                        if not chunk:
                            return
                        request += chunk
                    requests.append(request.split(b"\r\n", 1)[0])
                    body = b"<title>Local proxy response</title>"
                    connection.sendall(b"HTTP/1.1 200 OK\r\nContent-Length: " + str(len(body)).encode() + b"\r\nConnection: close\r\n\r\n" + body)
            except OSError:
                # Certificate rejection and idle browser connections can close before an HTTP request
                return

    with socketserver.ThreadingTCPServer(("127.0.0.1", 0), ProxyHandler) as server:
        server.daemon_threads = True
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            yield f"https://127.0.0.1:{server.server_address[1]}", certificate, requests
        finally:
            server.shutdown()
            thread.join(timeout=5)


@pytest.mark.e2e
@pytest.mark.parametrize("verify", [True, False])
# Exercises Chromium's HTTPS proxy handshake through the browser provider's launch options
def test_browser_source_https_proxy_verification(im_module, monkeypatch, tmp_path, untrusted_https_proxy, verify):
    proxy_url, certificate, requests = untrusted_https_proxy
    monkeypatch.setattr(im_module, "PROXY_ENABLED", True)
    monkeypatch.setattr(im_module, "PROXY_URL", proxy_url)
    monkeypatch.setattr(im_module, "PROXY_CERT_PATH", str(certificate))
    monkeypatch.setattr(im_module, "VERIFY_SSL", verify)
    monkeypatch.setattr(im_module, "FOLLOW_LIST_BROWSER_HEADLESS", True)
    with playwright_sync.sync_playwright() as driver:
        try:
            context = driver.chromium.launch_persistent_context(str(tmp_path / "browser-profile"), **im_module.browser_launch_options())
        except playwright_sync.Error as error:
            if "executable doesn't exist" not in str(error).casefold():
                raise
            pytest.skip("Chromium is not installed")
        try:
            page = context.pages[0]
            url = "http://browser-tls.invalid/"
            if verify:
                with pytest.raises(playwright_sync.Error, match="ERR_PROXY_CERTIFICATE_INVALID"):
                    page.goto(url, timeout=10000)
            else:
                page.goto(url, wait_until="domcontentloaded", timeout=10000)
                assert page.title() == "Local proxy response"
                assert b"GET http://browser-tls.invalid/ HTTP/1.1" in requests
        finally:
            context.close()


# Runs the real dashboard application on an ephemeral loopback port
@pytest.fixture
def dashboard_server(im_module, monkeypatch) -> Iterator[str]:
    # Targets added through the running app sync into the module-global list, so isolate it from later tests
    monkeypatch.setattr(im_module, "TARGET_USERNAMES", [])
    monkeypatch.setattr(im_module, "WEB_DASHBOARD_TEMPLATE_DIR", str(PROJECT_ROOT / "templates"))
    monkeypatch.setattr(im_module, "SESSION_USERNAME", "")
    monkeypatch.setattr(im_module, "SKIP_SESSION", True)
    monkeypatch.setattr(im_module, "INSTA_CHECK_INTERVAL", 5400)
    monkeypatch.setattr(im_module, "WEB_DASHBOARD_DATA", {"session": {"username": None, "active": False}, "targets": {"target.user": {"status": "Waiting", "posts": 7, "followers": 11, "followings": 5}}, "activities": [], "check_count": 2, "last_check": "Never", "next_check": "Pending", "is_monitoring": False})
    monkeypatch.setattr(im_module, "log_activity", lambda *args, **kwargs: None)
    app = im_module.create_web_dashboard_app()
    assert app is not None
    server = make_server("127.0.0.1", 0, app)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{server.server_port}/"
    server.shutdown()
    thread.join(timeout=5)


# Verifies rendered dashboard data, navigation and target creation in Chromium
@pytest.mark.e2e
def test_dashboard_user_flow_in_chromium(dashboard_server):
    server_url = dashboard_server
    page_errors = []
    with playwright_sync.sync_playwright() as playwright:
        browser = launch_chromium(playwright)
        page = browser.new_page()
        page.set_default_timeout(5000)
        page.on("pageerror", lambda error: page_errors.append(str(error)))
        response = page.goto(server_url, wait_until="domcontentloaded")
        assert response is not None
        assert response.ok
        playwright_sync.expect(page).to_have_title("Overthink")
        playwright_sync.expect(page.locator("#target-overview")).to_contain_text("target.user")
        page.locator('[data-page="targets"]').click()
        playwright_sync.expect(page.locator("#page-targets")).to_have_class(re.compile(r"\bactive\b"))
        playwright_sync.expect(page.locator("#media-reels")).to_be_visible()
        playwright_sync.expect(page.locator("#media-posts")).to_be_visible()
        playwright_sync.expect(page.locator("#media-general")).to_be_visible()
        assert page.locator("#page-targets").get_by_role("button", name="Add Target").count() == 0
        assert page_errors == []
        browser.close()


# Runs the dashboard seeded with a hostile Instagram-supplied media item
@pytest.fixture
def hostile_media_server(im_module, monkeypatch) -> Iterator[str]:
    # Targets added through the running app sync into the module-global list, so isolate it from later tests
    monkeypatch.setattr(im_module, "TARGET_USERNAMES", [])
    monkeypatch.setattr(im_module, "WEB_DASHBOARD_TEMPLATE_DIR", str(PROJECT_ROOT / "templates"))
    monkeypatch.setattr(im_module, "SESSION_USERNAME", "")
    monkeypatch.setattr(im_module, "SKIP_SESSION", True)
    monkeypatch.setattr(im_module, "INSTA_CHECK_INTERVAL", 5400)
    hostile_update = {
        "type": "Post",
        "caption": "holiday",
        "timestamp": "01 Jan 26 10:00",
        "user": "target.user",
        "is_story": False,
        "url": 'https://cdn.example/a.jpg" onerror="window.__xss_img=1',
        "post_url": 'https://www.instagram.com/p/x/" onmouseover="window.__xss_href=1" data-x="',
        "video_url": "javascript:window.__xss_scheme=1",
    }
    monkeypatch.setattr(im_module, "WEB_DASHBOARD_DATA", {"session": {"username": None, "active": False}, "targets": {"target.user": {"status": "Waiting", "fetched_updates": [hostile_update]}}, "activities": [], "check_count": 1, "last_check": "Never", "next_check": "Pending", "is_monitoring": False})
    monkeypatch.setattr(im_module, "log_activity", lambda *args, **kwargs: None)
    app = im_module.create_web_dashboard_app()
    assert app is not None
    server = make_server("127.0.0.1", 0, app)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{server.server_port}/"
    server.shutdown()
    thread.join(timeout=5)


# Verifies Instagram-supplied media URLs cannot break out of their attribute or smuggle a javascript scheme
@pytest.mark.e2e
def test_hostile_media_urls_do_not_execute_in_chromium(hostile_media_server):
    with playwright_sync.sync_playwright() as playwright:
        browser = launch_chromium(playwright)
        page = browser.new_page()
        page.set_default_timeout(5000)
        page.goto(hostile_media_server, wait_until="domcontentloaded")
        page.wait_for_selector(".fetched-history-item")

        assert page.evaluate("() => [window.__xss_img, window.__xss_href, window.__xss_scheme]") == [None, None, None]
        assert page.locator("[onerror]").count() == 0
        assert page.locator("[onmouseover]").count() == 0
        assert page.evaluate("() => Array.from(document.querySelectorAll('.fetched-history-item a')).every(a => a.protocol === 'http:' || a.protocol === 'https:')")

        browser.close()


# Mimics the structure of Instagram's follower dialog: a scrollable box that appends more entries as it scrolls
FOLLOW_DIALOG_PAGE = """
<html><body>
<div role="dialog">
  <div id="scroller" style="height:300px;overflow-y:auto">
    <div id="items"></div>
  </div>
</div>
<script>
  const items = document.getElementById('items');
  let next = 0;
  function add(count) {
    for (let i = 0; i < count; i++) {
      const link = document.createElement('a');
      link.setAttribute('href', '/user' + next + '/');
      link.textContent = 'user' + next;
      link.style.display = 'block';
      link.style.height = '60px';
      items.appendChild(link);
      next++;
    }
  }
  add(10);
  document.getElementById('scroller').addEventListener('scroll', () => { if (next < 30) add(10); });
  const dialog = document.querySelector('div[role="dialog"]');
  for (const href of ['/p/ABC123/', '/explore/tags/travel/', '/user0/followers/', '/', '/reels/audio/1/']) {
    const decoy = document.createElement('a');
    decoy.setAttribute('href', href);
    dialog.appendChild(decoy);
  }
</script>
</body></html>
"""


# Verifies the follower dialog scripts read real rendered markup, since those selectors are the fragile part
@pytest.mark.e2e
def test_follow_list_dialog_is_harvested_in_chromium(im_module):
    with playwright_sync.sync_playwright() as playwright:
        browser = launch_chromium(playwright)
        page = browser.new_page()
        page.set_default_timeout(5000)
        page.set_content(FOLLOW_DIALOG_PAGE)

        # The scroll event that appends the next page is asynchronous, so the delay must outlast a loaded CI runner
        batches = list(im_module.harvest_follow_list_dialog(page, 0.5))
        harvested = [name for batch in batches for name in batch]

        browser.close()

    # Every rendered profile link is read, scrolling loads the rest, and post, tag and sub-page links are ignored
    assert harvested == [f"user{index}" for index in range(30)]
    assert len(batches) > 1


# Keeps suggested accounts out of a follow list even when both sections contain profile links
@pytest.mark.e2e
def test_follow_list_suggestions_are_excluded_in_chromium(im_module):
    with playwright_sync.sync_playwright() as playwright:
        browser = launch_chromium(playwright)
        page = browser.new_page()
        page.set_content('<div role="dialog"><div><a href="/actual.user/">actual.user</a><a href="/actual.user/"><img alt="profile"></a></div><div><h4>Suggested for you</h4></div><div><a href="/suggested.user/">suggested.user</a></div><a href="/explore/people/">See All Suggestions</a></div>')

        names = [name for batch in im_module.harvest_follow_list_dialog(page, 0) for name in batch]

        assert names == ["actual.user"]
        browser.close()


# Opens count links from both profile layouts and waits for asynchronously rendered names
@pytest.mark.e2e
@pytest.mark.parametrize("kind", ["followers", "following"])
@pytest.mark.parametrize("legacy", [False, True])
def test_follow_list_count_links_open_in_chromium(im_module, kind, legacy):
    with playwright_sync.sync_playwright() as playwright:
        browser = launch_chromium(playwright)
        page = browser.new_page()
        page.set_default_timeout(1000)
        href = f"/target.user/{kind}/" if legacy else "#"
        # The direct URL also covers accounts whose display language differs from the browser locale
        label = "localized count" if legacy else f"6 {kind}"
        page.set_content(f'<button onclick="window.wrongControl = true">Following</button><a href="#">About followers</a><a href="#">6 {"following" if kind == "followers" else "followers"}</a><a id="count" href="{href}" role="link"><span>{label}</span></a>')
        page.locator("#count").evaluate("""link => link.addEventListener('click', event => {
          event.preventDefault();
          const dialog = document.createElement('div');
          dialog.setAttribute('role', 'dialog');
          document.body.appendChild(dialog);
          setTimeout(() => { dialog.innerHTML = '<a href="/first.user/">first.user</a><a href="/second.user/">second.user</a>'; }, 100);
        })""")

        im_module.open_browser_follow_list_dialog(page, "target.user", kind)
        names = [name for batch in im_module.harvest_follow_list_dialog(page, 0) for name in batch]

        assert names == ["first.user", "second.user"]
        assert page.evaluate("window.wrongControl") is None
        browser.close()


# Verifies the dialog scripts report a page with no follower dialog instead of harvesting the rest of it
@pytest.mark.e2e
def test_a_page_without_a_dialog_is_reported_in_chromium(im_module):
    with playwright_sync.sync_playwright() as playwright:
        browser = launch_chromium(playwright)
        page = browser.new_page()
        page.set_default_timeout(5000)
        page.set_content('<html><body><a href="/someone/">someone</a></body></html>')

        with pytest.raises(im_module.BrowserFollowListError):
            list(im_module.harvest_follow_list_dialog(page, 0))

        browser.close()
