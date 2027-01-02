"""Starts and stops mitmproxy in a background thread."""

from __future__ import annotations

import asyncio
import logging
import socket
import threading
import time
from typing import Any

from mitmproxy import options
from mitmproxy.tools.dump import DumpMaster

from ..config import Config
from .addon import InterceptAddon

logger = logging.getLogger(__name__)


class ProxyStartError(RuntimeError):
    pass


class ProxyRunner:
    """Owns the proxy thread and its asyncio event loop."""

    def __init__(self, config: Config, addon: InterceptAddon) -> None:
        self.config = config
        self.addon = addon
        self._thread: threading.Thread | None = None
        self._loop: asyncio.AbstractEventLoop | None = None
        self._master: DumpMaster | None = None
        self._error: str | None = None
        self._stopping = False

    @property
    def error(self) -> str | None:
        return self._error

    @property
    def is_alive(self) -> bool:
        return bool(self._thread and self._thread.is_alive())

    def start(self, timeout: float = 15.0) -> None:
        if self._thread and self._thread.is_alive():
            raise ProxyStartError("proxy is already running")
        self._check_port_available()
        self._stopping = False
        self._error = None
        self.addon.ready_event.clear()
        self._thread = threading.Thread(
            target=self._thread_main,
            name="Wiretap-proxy",
            daemon=True,
        )
        self._thread.start()

        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if self.addon.ready_event.wait(0.05):
                return
            if not self._thread.is_alive():
                break
        detail = self._error or "timed out waiting for the proxy to start"
        self.stop()
        raise ProxyStartError(detail)

    def stop(self) -> None:
        self._stopping = True
        master = self._master
        if master is not None:
            try:
                master.shutdown()
            except Exception:  # pragma: no cover - defensive
                logger.exception("error while shutting down mitmproxy")
        thread = self._thread
        if thread is not None:
            thread.join(timeout=5.0)
            if thread.is_alive():
                loop = self._loop
                if loop is not None:
                    try:
                        loop.call_soon_threadsafe(loop.stop)
                    except RuntimeError:
                        pass
                thread.join(timeout=2.0)
            if thread.is_alive():  # pragma: no cover - defensive
                logger.warning("proxy thread did not stop cleanly")

    # -- flow control (delegated to the addon) ----------------------------

    def resume_flow(self, flow_id: str, request_model: Any) -> None:
        self.addon.resume_flow(flow_id, request_model)

    def drop_flow(self, flow_id: str) -> None:
        self.addon.drop_flow(flow_id)

    # -- internals ---------------------------------------------------------

    def _check_port_available(self) -> None:
        host = self.config.host
        port = self.config.port
        try:
            infos = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
        except OSError as exc:
            raise ProxyStartError(
                f"invalid listen address {host}:{port}: {exc}"
            ) from exc
        if not infos:
            raise ProxyStartError(f"could not resolve listen address {host}")
        family, socktype, proto, _, sockaddr = infos[0]
        try:
            with socket.socket(family, socktype, proto) as sock:
                sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
                sock.bind(sockaddr)
        except OSError as exc:
            raise ProxyStartError(
                f"cannot listen on {host}:{port} ({exc.strerror or exc}). "
                "Is another proxy already running on that port?"
            ) from exc

    def _thread_main(self) -> None:
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        self._loop = loop
        try:
            opts = options.Options(
                listen_host=self.config.host,
                listen_port=self.config.port,
                confdir=str(self.config.confdir),
                ssl_insecure=self.config.ssl_insecure,
                mode=["regular"],
            )
            master = DumpMaster(
                opts,
                loop=loop,
                with_termlog=False,
                with_dumper=False,
            )
            self._master = master
            master.addons.add(self.addon)
            loop.run_until_complete(master.run())
        except Exception as exc:
            if self._stopping:
                logger.debug("proxy loop ended during shutdown: %s", exc)
            else:
                self._error = f"{type(exc).__name__}: {exc}"
                logger.exception("proxy thread failed")
        finally:
            try:
                pending = [task for task in asyncio.all_tasks(loop) if not task.done()]
                for task in pending:
                    task.cancel()
                if pending:
                    loop.run_until_complete(
                        asyncio.gather(*pending, return_exceptions=True)
                    )
            except Exception:  # pragma: no cover - best effort cleanup
                pass
            try:
                loop.close()
            except Exception:  # pragma: no cover
                pass
