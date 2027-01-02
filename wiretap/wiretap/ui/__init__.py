"""Rich-based terminal rendering helpers."""

from __future__ import annotations

import json

from rich.console import Console, Group
from rich.panel import Panel
from rich.syntax import Syntax
from rich.table import Table
from rich.text import Text

from ..models import RequestModel, ResponseModel

DEFAULT_MAX_BODY_CHARS = 12_000


def _headers_table(headers: list[tuple[str, str]]) -> Table:
    table = Table(
        show_header=True, header_style="bold magenta", box=None, pad_edge=False
    )
    table.add_column("Header", style="cyan", no_wrap=False, overflow="fold")
    table.add_column("Value", overflow="fold")
    for name, value in headers:
        table.add_row(Text(name), Text(value))
    if not headers:
        table.add_row(Text("(no headers)", style="dim"), Text(""))
    return table


def _body_renderable(
    body: bytes,
    content_type: str | None,
    *,
    max_chars: int = DEFAULT_MAX_BODY_CHARS,
) -> object:
    if not body:
        return Text("(no body)", style="dim")

    try:
        text = body.decode("utf-8")
    except UnicodeDecodeError:
        return Text(f"Binary body ({len(body)} bytes)", style="yellow")

    truncated = False
    if len(text) > max_chars:
        text = text[:max_chars]
        truncated = True

    renderable: object
    if content_type and "json" in content_type.lower():
        try:
            parsed = json.loads(text)
            pretty = json.dumps(parsed, indent=2, ensure_ascii=False)
            if len(pretty) > max_chars * 2:
                pretty = pretty[: max_chars * 2]
                truncated = True
            renderable = Syntax(
                pretty, "json", word_wrap=True, background_color="default"
            )
        except (json.JSONDecodeError, ValueError):
            renderable = Text(text)
    else:
        renderable = Text(text)

    if truncated:
        return Group(
            renderable,
            Text(
                f"\n... truncated for display ({len(body)} bytes total)",
                style="dim italic",
            ),
        )
    return renderable


def _metadata_line(request: RequestModel) -> Text:
    line = Text()
    line.append(f"{request.method} ", style="bold green")
    line.append(request.url, style="bold")
    return line


def render_request(
    request: RequestModel,
    console: Console,
    *,
    title: str = "Intercepted Request",
    max_body_chars: int = DEFAULT_MAX_BODY_CHARS,
) -> None:
    console.rule(title, style="cyan")
    console.print(_metadata_line(request))
    console.print(_headers_table(request.headers))
    content_type = request.get_header("content-type")
    console.print(
        Panel(
            _body_renderable(request.body, content_type, max_chars=max_body_chars),
            title="Body",
            title_align="left",
            border_style="dim",
        )
    )


def _status_style(status_code: int) -> str:
    if 200 <= status_code < 300:
        return "green"
    if 300 <= status_code < 400:
        return "cyan"
    if 400 <= status_code < 500:
        return "yellow"
    if status_code >= 500:
        return "red"
    return "white"


def render_response(
    response: ResponseModel,
    console: Console,
    *,
    title: str = "Response",
    max_body_chars: int = DEFAULT_MAX_BODY_CHARS,
) -> None:
    console.rule(title, style="green")
    status = f"{response.status_code} {response.reason}".strip()
    console.print(Text(status, style=f"bold {_status_style(response.status_code)}"))
    console.print(_headers_table(response.headers))
    content_type = response.get_header("content-type")
    console.print(
        Panel(
            _body_renderable(response.body, content_type, max_chars=max_body_chars),
            title="Body",
            title_align="left",
            border_style="dim",
        )
    )


def render_error(console: Console, message: str) -> None:
    console.print(Text(f"Error: {message}", style="bold red"))
