"""Overthink removed email/webhook/proxy delivery: senders are inert and nothing leaves the machine."""

import pytest


def test_send_email_is_inert(im_module):
    assert im_module.send_email("s", "b", "", True) != 0
    assert im_module.send_email("s", "b", "", True, report_delivery=True) != 0


def test_send_webhook_is_inert(im_module):
    assert im_module.send_webhook("Title", "Body") != 0


def test_send_notification_channels_reports_undelivered(im_module):
    assert im_module.send_notification_channels("status", "s", "b", email_enabled=True, webhook_enabled=True) == (False, False)


def test_story_and_alert_notifiers_are_inert(im_module):
    assert im_module.send_story_item_notifications("u", "photo", "t", "e", [], [], "cap", 1, "http://x/y.jpg") is False
    assert im_module.notify_monitoring_error("u", None, "t", 1, 60, {}) is False
    assert im_module.notify_monitoring_recovery("u", {}) is False
    assert im_module.notify_session_flagged("u", "e", "m") is False


def test_proxies_always_direct(im_module, monkeypatch):
    monkeypatch.setattr(im_module, "PROXY_ENABLED", True)
    monkeypatch.setattr(im_module, "PROXY_URL", "http://proxy.example.test:8080")
    monkeypatch.setattr(im_module, "PROXY_MEDIA", True)
    assert im_module.get_proxies() == {}
    assert im_module.get_media_proxies() == {}
    assert im_module.browser_proxy_settings() is None
    assert im_module.refresh_proxy_if_needed(None, "u") is None


def test_test_endpoints_report_removed(im_module, monkeypatch):
    import os

    template_dir = os.path.join(os.path.dirname(os.path.abspath(im_module.__file__)), "templates")
    monkeypatch.setattr(im_module, "WEB_DASHBOARD_TEMPLATE_DIR", template_dir)
    app = im_module.create_web_dashboard_app()
    assert app is not None
    client = app.test_client()
    assert client.post("/api/test-email", json={}).status_code == 410
    assert client.post("/api/test-webhook", json={}).status_code == 410
