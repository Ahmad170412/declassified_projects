"""mitmproxy addon that pauses every request for the core intercept loop."""

from __future__ import annotations

import asyncio
import logging
import queue
import threading
from typing import Any

from ..filters import should_skip_request
from ..http_utils import (
    apply_request_to_flow,
    request_model_from_mitm,
    response_model_from_mitm,
)
from ..models import RequestModel
from ..state import FlowStore

logger = logging.getLogger(__name__)


class InterceptAddon:
    """Pauses each HTTP request until the UI resumes or drops it."""

    def __init__(
        self,
        store: FlowStore,
        incoming_queue: "queue.Queue[str]",
        *,
        auto_forward: float = 0.0,
        filter_noise: bool = True,
    ) -> None:
        self.store = store
        self.incoming_queue = incoming_queue
        self.auto_forward = float(auto_forward or 0.0)
        self.filter_noise = filter_noise
        self.ready_event = threading.Event()
        self._loop: asyncio.AbstractEventLoop | None = None
        self._lock = threading.RLock()
        self._live: dict[str, Any] = {}
        self._dropped: set[str] = set()

    # -- mitmproxy lifecycle hooks ----------------------------------------

    def running(self) -> None:
        self._loop = asyncio.get_running_loop()
        self.ready_event.set()

    def log(self, entry: Any) -> None:
        try:
            logger.info("mitmproxy: %s", entry.msg)
        except Exception:  # pragma: no cover - logging must never break traffic
            pass

    # -- mitmproxy hooks ---------------------------------------------------

    async def request(self, flow: Any) -> None:
        flow_id = str(flow.id)
        if self.filter_noise and should_skip_request(
            str(flow.request.url), flow.request.headers
        ):
            logger.debug(
                "auto-forwarding filtered request %s %s",
                flow.request.method,
                flow.request.url,
            )
            return
        try:
            request_model = request_model_from_mitm(flow.request)
        except Exception:
            logger.exception(
                "could not snapshot request for flow %s; forwarding unchanged", flow_id
            )
            return

        self._loop = asyncio.get_running_loop()
        flow.intercept()
        with self._lock:
            self._live[flow_id] = flow

        try:
            self.store.add_intercepted(flow_id, request_model)
            self.incoming_queue.put(flow_id)
        except Exception:
            logger.exception(
                "could not register flow %s; forwarding unchanged", flow_id
            )
            with self._lock:
                self._live.pop(flow_id, None)
            flow.resume()
            return

        timeout = self.auto_forward if self.auto_forward > 0 else None
        try:
            while True:
                try:
                    if timeout is not None:
                        await asyncio.wait_for(flow.wait_for_resume(), timeout=timeout)
                    else:
                        await flow.wait_for_resume()
                    break
                except asyncio.TimeoutError:
                    claimed = self.store.mark_auto_forwarded(flow_id)
                    if claimed is None:
                        # The UI already took ownership (resend or drop); wait for it.
                        await flow.wait_for_resume()
                        break
                    logger.info("auto-forwarding flow %s after %.1fs", flow_id, timeout)
                    with self._lock:
                        self._live.pop(flow_id, None)
                        self._dropped.discard(flow_id)
                    flow.resume()
                    return
        except asyncio.CancelledError:
            with self._lock:
                self._live.pop(flow_id, None)
                self._dropped.discard(flow_id)
            self.store.set_error(
                flow_id, "client disconnected before the request was resumed"
            )
            raise
        except Exception as exc:  # pragma: no cover - defensive
            logger.exception("error waiting for resume on flow %s", flow_id)
            with self._lock:
                self._live.pop(flow_id, None)
            try:
                flow.resume()
            except Exception:
                pass
            self.store.set_error(flow_id, f"internal error while intercepting: {exc}")
            return

        with self._lock:
            self._live.pop(flow_id, None)
            should_drop = flow_id in self._dropped
            self._dropped.discard(flow_id)

        if should_drop:
            try:
                flow.kill()
            except Exception as exc:  # pragma: no cover - defensive
                logger.exception("could not drop flow %s", flow_id)
                self.store.set_error(flow_id, f"could not drop flow: {exc}")

    def response(self, flow: Any) -> None:
        if flow.response is None:
            return
        try:
            response_model = response_model_from_mitm(flow.response)
        except Exception as exc:  # pragma: no cover - defensive
            logger.exception("could not capture response for flow %s", flow.id)
            self.store.set_error(str(flow.id), f"could not capture response: {exc}")
            return
        self.store.set_response(str(flow.id), response_model)

    def error(self, flow: Any) -> None:
        error = getattr(flow, "error", None)
        self.store.set_error(str(flow.id), str(error) if error else "proxy error")

    # -- UI thread API -----------------------------------------------------

    def resume_flow(self, flow_id: str, request_model: RequestModel) -> None:
        loop = self._loop
        if loop is None or loop.is_closed():
            self.store.set_error(flow_id, "proxy is not running")
            return
        try:
            loop.call_soon_threadsafe(self._resume_on_loop, flow_id, request_model)
        except RuntimeError as exc:
            self.store.set_error(flow_id, f"proxy is not running: {exc}")

    def drop_flow(self, flow_id: str) -> None:
        loop = self._loop
        if loop is None or loop.is_closed():
            self.store.set_error(flow_id, "proxy is not running")
            return
        try:
            loop.call_soon_threadsafe(self._drop_on_loop, flow_id)
        except RuntimeError as exc:
            self.store.set_error(flow_id, f"proxy is not running: {exc}")

    # -- loop-thread callbacks --------------------------------------------

    def _resume_on_loop(self, flow_id: str, request_model: RequestModel) -> None:
        with self._lock:
            flow = self._live.get(flow_id)
        if flow is None:
            self.store.set_error(flow_id, "flow is no longer intercepted")
            return
        try:
            apply_request_to_flow(flow, request_model)
        except Exception as exc:
            logger.exception("could not apply edits to flow %s", flow_id)
            self.store.set_error(flow_id, f"could not apply edits: {exc}")
            with self._lock:
                self._dropped.add(flow_id)
            flow.resume()
            return
        flow.resume()

    def _drop_on_loop(self, flow_id: str) -> None:
        with self._lock:
            flow = self._live.get(flow_id)
            if flow is None:
                self.store.set_error(flow_id, "flow is no longer intercepted")
                return
            self._dropped.add(flow_id)
        flow.resume()
