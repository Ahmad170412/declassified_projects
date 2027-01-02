from __future__ import annotations

import pytest
from mitmproxy.http import Headers

from wiretap.filters import (
    is_chrome_noise_url,
    is_passive_asset,
    is_prefetch,
    should_skip_request,
)


@pytest.mark.parametrize(
    "url",
    [
        # Observed in a real Chrome session (New Tab Page + omnibox).
        "https://www.google.com/async/ddljson?async=ntp:2,anim:1",
        "https://www.google.com/complete/s?client=chrome-omni&q=bir",
        "https://www.google.com/async/newtab_ogb?hl=en-GB&async=fixed:0",
        "https://www.google.com/search/warmup.html",
        "https://www.google.com/async/folae?async=_fmt:pb&udm=50",
        "https://www.google.com/gen_204?atyp=csi&ei=abc",
        "https://www.google.com/coac?coac=1",
        "https://www.google.com/logos/doodles/2026/logo.png",
        # Chrome background services.
        "http://clients2.google.com/time/1/current?cup2key=x",
        "https://clients2.google.com/service/update2/request",
        "https://clientservices.googleapis.com/chrome-variations/seed?osname=mac",
        "https://update.googleapis.com/service/update2/json",
        "https://optimizationguide-pa.googleapis.com/v1:GetModels?key=x",
        "https://safebrowsing.googleapis.com/v4/threatListUpdates:fetch",
        "https://content-autofill.googleapis.com/v1/forms:get",
        "https://accounts.google.com/ListAccounts?gpsia=1&json=standard",
        "https://accounts.google.com/RotateCookies",
        "https://www.gstatic.com/ohttp_gateway/hpke_public_keys/v1/sbc_prod",
        "https://www.gstatic.com/og/_/ss/k=og.qtm.x/m=qmd",
        "https://www.gstatic.com/images/branding/googlelogo/svg/googlelogo.svg",
        "https://ogads-pa.clients6.google.com/$rpc/google.internal.onegoogle.asyncdata.v1.AsyncDataService/GetAsyncData",
        "https://play.google.com/log?format=json&hasfast=true",
        "https://play.googleapis.com/log?format=json",
        "https://chromewebstore.googleapis.com/updates",
        "https://translate.googleapis.com/translate_a/t?client=chrome",
        "https://example.com/favicon.ico",
        "https://example.com/favicon.ico?v=2",
    ],
)
def test_chrome_noise_urls_are_filtered(url: str) -> None:
    assert is_chrome_noise_url(url)


@pytest.mark.parametrize(
    "url",
    [
        "https://www.google.com/search?q=bird&oq=bird",
        "https://www.google.com/",
        "https://accounts.google.com/v3/signin/identifier?continue=x",
        "https://play.google.com/store/apps",
        "https://example.com/",
        "https://example.com/app.js",
        "https://example.com/logo.png",
        "https://example.com/favicon.ico.png",
    ],
)
def test_real_navigation_and_resource_urls_are_not_noise(url: str) -> None:
    assert not is_chrome_noise_url(url)


def test_prefetch_detection() -> None:
    assert is_prefetch(
        Headers(sec_purpose="prefetch;prerender", sec_fetch_dest="document")
    )
    assert is_prefetch({"Purpose": "prefetch"})
    assert is_prefetch({"X-Moz": "prefetch"})
    assert not is_prefetch(Headers(sec_fetch_dest="document"))


def test_passive_asset_detection() -> None:
    for dest in ("image", "script", "style", "font", "media", "manifest", "report"):
        assert is_passive_asset({"Sec-Fetch-Dest": dest})
    for dest in ("document", "iframe", "empty", "worker", "serviceworker", ""):
        assert not is_passive_asset({"Sec-Fetch-Dest": dest})
    assert not is_passive_asset({})


def test_should_skip_request_combines_all_rules() -> None:
    # A navigation to a real page is intercepted.
    assert not should_skip_request(
        "https://example.com/page",
        Headers(sec_fetch_dest="document", sec_fetch_mode="navigate"),
    )
    # A fetch/XHR API call is intercepted.
    assert not should_skip_request(
        "https://example.com/api/data",
        Headers(sec_fetch_dest="empty", sec_fetch_mode="cors"),
    )
    # NTP and omnibox suggestions are skipped even though they look like fetch.
    assert should_skip_request(
        "https://www.google.com/complete/s?client=chrome-omni&q=bird",
        Headers(sec_fetch_dest="empty", sec_fetch_mode="no-cors"),
    )
    # Static page dependencies are skipped.
    assert should_skip_request(
        "https://example.com/app.js",
        Headers(sec_fetch_dest="script", sec_fetch_mode="no-cors"),
    )
    # Prefetches are skipped even though they look like navigations.
    assert should_skip_request(
        "https://example.com/next",
        Headers(sec_fetch_dest="document", sec_purpose="prefetch;prerender"),
    )
    # favicon.ico is skipped.
    assert should_skip_request(
        "https://example.com/favicon.ico",
        Headers(sec_fetch_dest="image"),
    )
