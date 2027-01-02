"""Default filtering for browser-generated noise.

Wiretap's dedicated Chrome instance (and Chrome in general) produces a lot of
traffic the user did not explicitly ask for:

* Chrome's New Tab Page (NTP) fetches logos, OneGoogle data, doodles, etc.
* Omnibox search suggestions hit ``google.com/complete/...``.
* Prefetch/prerender requests fire ahead of an actual navigation.
* Background services check time, updates, accounts, Safe Browsing, ...
* Every page pulls in scripts, stylesheets, images, fonts, and media.

With the default smart filter, these are forwarded transparently by mitmproxy
and never enter the intercept queue. Navigations and fetch/XHR requests are
still intercepted. Pass ``--intercept-all`` to intercept everything.
"""

from __future__ import annotations

from typing import Any
from urllib.parse import urlsplit

# Sec-Fetch-Dest values that mean "passive page dependency", not an action the
# user initiated. Scripts are included: they are page assets, not API calls.
PASSIVE_FETCH_DESTS = frozenset(
    {
        "audio",
        "embed",
        "font",
        "image",
        "manifest",
        "media",
        "object",
        "paintworklet",
        "audioworklet",
        "report",
        "script",
        "style",
        "texttrack",
        "track",
        "video",
    }
)

# Entire hosts that only exist for browser background services.
_CHROME_NOISE_HOSTS = frozenset(
    {
        "clients2.google.com",
        "clientservices.googleapis.com",
        "update.googleapis.com",
        "optimizationguide-pa.googleapis.com",
        "safebrowsing.googleapis.com",
        "safebrowsing.google.com",
        "content-autofill.googleapis.com",
        "chromewebstore.googleapis.com",
        "play.googleapis.com",
        "ogads-pa.clients6.google.com",
        "translate.googleapis.com",
    }
)

# Host-specific paths for services that also serve real user traffic on other
# paths (e.g. accounts.google.com sign-in pages must stay interceptable).
_CHROME_NOISE_PATHS: dict[str, tuple[str, ...]] = {
    "www.google.com": (
        "/async/",  # New Tab Page / search-page async widgets
        "/complete/",  # omnibox suggestions
        "/gen_204",
        "/search/warmup",
        "/logos/doodles/",
        "/coac",
    ),
    "accounts.google.com": (
        "/ListAccounts",
        "/CheckConnection",
        "/GetMultiLoginAccounts",
        "/RotateCookies",
    ),
    "www.gstatic.com": (
        "/og/",  # OneGoogle bar used by the New Tab Page
        "/ohttp_gateway/",
        "/images/branding/googlelogo/",
    ),
    "play.google.com": ("/log",),
}


def _url_parts(url: str) -> tuple[str, str]:
    try:
        parsed = urlsplit(url)
    except ValueError:
        return "", ""
    return (parsed.hostname or "").lower(), parsed.path or ""


def is_chrome_noise_url(url: str) -> bool:
    """True for Chrome-internal background/NTP/omnibox requests."""
    host, path = _url_parts(url)
    if not host:
        return False
    if host in _CHROME_NOISE_HOSTS:
        return True
    for prefix in _CHROME_NOISE_PATHS.get(host, ()):
        if path.startswith(prefix):
            return True
    # Browsers request the favicon automatically; it is rarely part of a test.
    return path.endswith("/favicon.ico")


def _header_value(headers: Any, name: str) -> str:
    if headers is None:
        return ""
    getter = getattr(headers, "get", None)
    value = getter(name) if callable(getter) else None
    if value is None and hasattr(headers, "items"):
        # Fall back to a case-insensitive scan for plain dicts.
        target = name.lower()
        for key, candidate in headers.items():
            if str(key).lower() == target:
                value = candidate
                break
    if isinstance(value, (list, tuple)):
        value = value[0] if value else ""
    return str(value or "")


def is_prefetch(headers: Any) -> bool:
    """True for speculative prefetch/prerender requests."""
    for name in ("sec-purpose", "purpose", "x-purpose", "x-moz"):
        value = _header_value(headers, name).lower()
        if value and ("prefetch" in value or "prerender" in value):
            return True
    return False


def is_passive_asset(headers: Any) -> bool:
    """True for requests the browser makes for passive page dependencies."""
    dest = _header_value(headers, "sec-fetch-dest").strip().lower()
    return dest in PASSIVE_FETCH_DESTS


def should_skip_request(url: str, headers: Any) -> bool:
    """Return True when the default smart filter should forward untouched."""
    if is_chrome_noise_url(url):
        return True
    if is_prefetch(headers):
        return True
    return is_passive_asset(headers)
