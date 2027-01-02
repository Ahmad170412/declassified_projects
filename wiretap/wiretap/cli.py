"""Command-line entry point and application wiring."""

from __future__ import annotations

import argparse
import logging
import logging.handlers
import queue
import signal
import webbrowser
from pathlib import Path

from rich.console import Console
from rich.text import Text
from werkzeug.serving import make_server

from .browser import BrowserError, close_chrome, launch_chrome
from .config import Config
from .proxy.addon import InterceptAddon
from .proxy.certs import CertError, ensure_ca, setup_ca
from .proxy.runner import ProxyRunner, ProxyStartError
from .replay import ReplayError, replay_request
from .state import FlowStore
from .storage import StorageError, load_flow
from .ui import render_error, render_request, render_response
from .web.server import create_app

logger = logging.getLogger(__name__)


def build_parser() -> argparse.ArgumentParser:
    defaults = Config()
    parser = argparse.ArgumentParser(
        prog="python3 main.py",
        description="Wiretap: intercept, modify, and resend HTTP(S) requests "
        "from a local web console.",
    )
    parser.add_argument(
        "--host", default=defaults.host, help="proxy listen host (default: %(default)s)"
    )
    parser.add_argument(
        "--port",
        type=int,
        default=defaults.port,
        help="proxy listen port (default: %(default)s)",
    )
    parser.add_argument(
        "--gui-port",
        type=int,
        default=defaults.gui_port,
        help="port for the local web console (default: %(default)s)",
    )
    parser.add_argument(
        "--no-open",
        action="store_true",
        help="do not open the web console in your default browser",
    )
    parser.add_argument(
        "--confdir",
        type=Path,
        default=None,
        help=f"directory for the proxy CA certificate (default: {defaults.confdir})",
    )
    parser.add_argument(
        "--sessions-dir",
        type=Path,
        default=None,
        help=f"directory for saved request JSON files (default: {defaults.sessions_dir})",
    )
    parser.add_argument(
        "--no-browser",
        action="store_true",
        help="do not launch the dedicated Chrome instance",
    )
    parser.add_argument(
        "--intercept-all",
        action="store_true",
        help="intercept every request, including browser background traffic and passive assets "
        "(skipped by default)",
    )
    parser.add_argument(
        "--chrome-path",
        type=Path,
        default=None,
        help="path to the Google Chrome executable",
    )
    parser.add_argument(
        "--keep-browser",
        action="store_true",
        help="leave the dedicated Chrome running on exit",
    )
    parser.add_argument(
        "--setup-ca",
        action="store_true",
        help="generate the proxy CA and add it to the macOS Keychain as trusted, then exit",
    )
    parser.add_argument(
        "--auto-forward",
        type=float,
        default=defaults.auto_forward,
        metavar="SECONDS",
        help="automatically forward an untouched intercepted request after SECONDS (0 disables)",
    )
    parser.add_argument(
        "--response-timeout",
        type=float,
        default=defaults.response_timeout,
        metavar="SECONDS",
        help="how long the console waits for a response before giving up on it (default: %(default)s)",
    )
    parser.add_argument(
        "--ssl-insecure",
        action="store_true",
        help="do not verify upstream server certificates",
    )
    parser.add_argument(
        "--replay",
        type=Path,
        default=None,
        metavar="JSON",
        help="replay a previously saved flow JSON directly (no proxy or console), then exit",
    )
    parser.add_argument(
        "--replay-insecure",
        action="store_true",
        help="with --replay, do not verify the target's TLS certificate",
    )
    return parser


def _configure_logging(config: Config) -> None:
    config.logs_dir.mkdir(parents=True, exist_ok=True)
    log_path = config.logs_dir / "wiretap.log"
    handler = logging.handlers.RotatingFileHandler(
        log_path, maxBytes=1_000_000, backupCount=2, encoding="utf-8"
    )
    handler.setFormatter(
        logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s")
    )
    for name in ("wiretap", "mitmproxy", "werkzeug"):
        logger = logging.getLogger(name)
        logger.setLevel(logging.WARNING if name == "werkzeug" else logging.INFO)
        if not any(
            getattr(existing, "_wiretap_handler", False)
            for existing in logger.handlers
        ):
            handler._wiretap_handler = True  # type: ignore[attr-defined]
            logger.addHandler(handler)
        logger.propagate = False


def _build_config(args: argparse.Namespace) -> Config:
    defaults = Config()
    return Config(
        host=args.host,
        port=args.port,
        gui_host=defaults.gui_host,
        gui_port=args.gui_port,
        open_gui=not args.no_open,
        confdir=args.confdir if args.confdir is not None else defaults.confdir,
        sessions_dir=args.sessions_dir
        if args.sessions_dir is not None
        else defaults.sessions_dir,
        logs_dir=defaults.logs_dir,
        chrome_profile_dir=defaults.chrome_profile_dir,
        chrome_path=args.chrome_path,
        no_browser=args.no_browser,
        setup_ca=args.setup_ca,
        intercept_all=args.intercept_all,
        auto_forward=args.auto_forward,
        response_timeout=args.response_timeout,
        replay=args.replay,
        replay_insecure=args.replay_insecure,
        keep_browser=args.keep_browser,
        ssl_insecure=args.ssl_insecure,
    )


def _run_replay(config: Config, console: Console) -> int:
    assert config.replay is not None
    try:
        record = load_flow(config.replay)
    except StorageError as exc:
        render_error(console, str(exc))
        return 1
    render_request(record.request, console, title=f"Replaying {config.replay.name}")
    try:
        response = replay_request(
            record.request,
            timeout=config.response_timeout,
            verify=not config.replay_insecure,
        )
    except ReplayError as exc:
        render_error(console, str(exc))
        return 1
    render_response(response, console, title="Response")
    return 0


def _print_startup(
    config: Config,
    console: Console,
    *,
    browser_started: bool,
    browser_message: str | None,
) -> None:
    console.print()
    console.print(Text("Wiretap", style="bold"))
    console.print(
        Text.assemble(("  Console  ", "dim"), (config.gui_url, "bold green"))
    )
    console.print(Text.assemble(("  Proxy    ", "dim"), (config.proxy_url, "bold")))
    if browser_started:
        console.print(
            Text(
                f"  Chrome   dedicated window launched (profile: {config.chrome_profile_dir})",
                style="green",
            )
        )
    elif browser_message:
        console.print(Text(f"  Chrome   {browser_message}", style="yellow"))
    console.print(Text("Press Ctrl+C to stop.", style="dim"))


def run(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if not (1 <= args.port <= 65535):
        parser.error("--port must be between 1 and 65535")
    if not (1 <= args.gui_port <= 65535):
        parser.error("--gui-port must be between 1 and 65535")
    if args.gui_port == args.port:
        parser.error("--gui-port must differ from --port")
    if args.auto_forward < 0:
        parser.error("--auto-forward must be >= 0")
    if args.response_timeout <= 0:
        parser.error("--response-timeout must be > 0")

    config = _build_config(args)
    console = Console()

    if config.replay is not None:
        return _run_replay(config, console)

    try:
        ensure_ca(config.confdir)
    except CertError as exc:
        render_error(console, str(exc))
        return 1

    if config.setup_ca:
        try:
            cert_path, newly_trusted, already_trusted = setup_ca(config.confdir)
        except CertError as exc:
            render_error(console, str(exc))
            return 1
        if already_trusted:
            console.print(
                Text(f"Proxy CA is already trusted: {cert_path}", style="bold green")
            )
        elif newly_trusted:
            console.print(
                Text(f"Proxy CA generated and trusted: {cert_path}", style="bold green")
            )
            console.print(
                Text(
                    "To remove trust later, delete it in Keychain Access (login keychain).",
                    style="dim",
                )
            )
        return 0

    config.ensure_dirs()
    _configure_logging(config)

    store = FlowStore()
    incoming_queue: queue.Queue[str] = queue.Queue()
    addon = InterceptAddon(
        store,
        incoming_queue,
        auto_forward=config.auto_forward,
        filter_noise=not config.intercept_all,
    )
    runner = ProxyRunner(config, addon)

    try:
        runner.start()
    except ProxyStartError as exc:
        render_error(console, str(exc))
        return 1

    browser_proc = None
    browser_started = False
    browser_message: str | None = None
    if not config.no_browser:
        try:
            browser_proc = launch_chrome(
                config.chrome_profile_dir,
                config.host,
                config.port,
                chrome_path=config.chrome_path,
            )
            browser_started = True
        except BrowserError as exc:
            browser_message = (
                f"could not launch dedicated Chrome ({exc}); the proxy and "
                "console are still running."
            )
    else:
        browser_message = "launch disabled (--no-browser)."

    web_app = create_app(config, store, runner, browser_started=browser_started)
    try:
        gui_server = make_server(
            config.gui_host, config.gui_port, web_app, threaded=True
        )
    except OSError as exc:
        close_chrome(browser_proc)
        runner.stop()
        render_error(
            console,
            f"cannot start the web console on {config.gui_url} "
            f"({exc.strerror or exc}). Is the console port already in use? "
            "Pass --gui-port <port> to use a different one.",
        )
        return 1

    _print_startup(
        config,
        console,
        browser_started=browser_started,
        browser_message=browser_message,
    )

    if config.open_gui:
        try:
            webbrowser.open(config.gui_url, new=2)
        except Exception:  # pragma: no cover - browser opening is best effort
            logger.exception("could not open the web console in a browser")

    exit_code = 0

    def _handle_sigterm(signum: int, frame: object) -> None:
        raise KeyboardInterrupt

    previous_sigterm = signal.getsignal(signal.SIGTERM)
    try:
        signal.signal(signal.SIGTERM, _handle_sigterm)
    except (ValueError, OSError):  # pragma: no cover - non-main thread
        previous_sigterm = None

    try:
        gui_server.serve_forever()
    except KeyboardInterrupt:
        console.print()
        console.print(Text("Shutting down...", style="dim"))
    finally:
        try:
            gui_server.server_close()
        except Exception:  # pragma: no cover - defensive
            pass
        runner.stop()
        if browser_proc is not None and not config.keep_browser:
            close_chrome(browser_proc)
        elif browser_proc is not None and config.keep_browser:
            console.print(
                Text(
                    "Dedicated Chrome left running (--keep-browser); its proxy is now stopped.",
                    style="dim",
                )
            )
        if previous_sigterm is not None:
            try:
                signal.signal(signal.SIGTERM, previous_sigterm)
            except (ValueError, OSError):  # pragma: no cover
                pass
    return exit_code
