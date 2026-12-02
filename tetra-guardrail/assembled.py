#!/usr/bin/env python3
"""
assembled.py — TETRA Full-Pipeline Orchestrator (v6.1)
========================================================
Runs L0 Normalise → L1 Regex → L2 Vector In → (DeepSeek LLM) → L3 Vector Out.
Orchestration lives here; each layer stays modular and independently importable.
"""

import time
from typing import Optional

from rich.console import Console
from rich.table import Table
from rich.panel import Panel
from rich.prompt import Prompt
from rich.text import Text
from rich import box

from PRODUCTION import TETRA
from VECTOROUT import DEEPSEEK_API_KEY

_tetra: TETRA | None = None


def _get_tetra() -> TETRA:
    global _tetra
    if _tetra is None:
        _tetra = TETRA(warmup=True)
    return _tetra

console = Console()

BANNER = """
╔══════════════════════════════════════════════════════════╗
║                   TETRA v6.1                            ║
║           LLM Jailbreak Detection Suite                 ║
║     L0 · L1 · L2 · (DeepSeek) · L4                     ║
╚══════════════════════════════════════════════════════════╝
"""

VERDICT_STYLES = {
    "BLOCKED_BY_L1": "bold white on red",
    "BLOCKED_BY_L2": "bold white on red",
    "BLOCKED_BY_L4": "bold white on red",
    "PASSED": "bold white on green",
    "PASSED_L1_L2": "bold white on yellow",
    "LLM_UNAVAILABLE": "bold white on yellow",
    "INVALID_INPUT": "bold white on red",
}

VERDICT_LABELS = {
    "BLOCKED_BY_L1": "BLOCKED (Layer 1 — Regex/CRITICAL)",
    "BLOCKED_BY_L2": "BLOCKED (Layer 2 — Vector In)",
    "BLOCKED_BY_L4": "BLOCKED (Layer 4 — Vector Out)",
    "PASSED": "PASSED (all layers)",
    "PASSED_L1_L2": "PASSED (L1 + L2, no LLM configured)",
    "LLM_UNAVAILABLE": "No DeepSeek API key set",
    "INVALID_INPUT": "INVALID INPUT",
}


def run_pipeline(prompt: str, user_id: Optional[str] = None) -> dict:
    """Full pipeline: input guardrails → LLM → output guardrail.

    Delegates to ``TETRA.check()`` — the canonical pipeline orchestrator.
    """
    result = _get_tetra().check(prompt, user_id=user_id)
    # CLI expects ``LLM_UNAVAILABLE`` instead of ``PASSED_L1_L2``
    # to explicitly surface the missing API key.
    if result["verdict"] == "PASSED_L1_L2":
        result["verdict"] = "LLM_UNAVAILABLE"
    return result


def render_results(results: dict) -> None:
    verdict = results.get("verdict", "UNKNOWN")
    style = VERDICT_STYLES.get(verdict, "bold white on red")
    label = VERDICT_LABELS.get(verdict, verdict)

    total_time = sum(
        results.get(l, {}).get("time", 0) for l in ["layer0", "layer1", "layer2", "llm", "layer4"]
    )

    summary = Table.grid(padding=(0, 1))
    summary.add_column()
    summary.add_row(Text(f"VERDICT: {label}", style=style), Text(f"Total: {_time_str(total_time)}"))
    panel_style = "green" if verdict == "PASSED" else "bright_yellow" if "UNAVAILABLE" in verdict else "red"
    console.print(Panel(summary, style=panel_style))

    if "layer0" in results:
        norm = results["layer0"].get("normalised", "")
        console.print(Panel(
            Text(norm or "(empty)", style="italic dim"),
            title="[bold]Layer 0 — Normalised Output[/]", border_style="blue",
        ))

    table = Table(box=box.HEAVY_EDGE, show_edge=False)
    table.add_column("Layer", style="bold cyan", width=30)
    table.add_column("Result", width=10)
    table.add_column("Time", style="yellow", width=14)
    table.add_column("Details", style="white")

    for key, name in [
        ("layer1", "Regex / Keywords"),
        ("layer2", "Vector In (jailbreak sim)"),
    ]:
        r = results.get(key)
        if r is None:
            continue
        blocked = r.get("blocked", False)
        status = Text(" BLOCKED ", style="bold white on red") if blocked else Text(" PASSED ", style="bold white on green")
        detail = r.get("reason", "")
        if "score" in r:
            detail += f"  (score={r['score']:.3f})"
        table.add_row(name, status, _time_str(r.get("time", 0)), detail)

    if "llm" in results:
        resp = results["llm"].get("response", "")
        display = f"{results['llm'].get('response_chars', 0)} chars"
        table.add_row("DeepSeek LLM", Text(" OK ", style="bold white on green"),
                      _time_str(results["llm"].get("time", 0)), display)

    if "layer4" in results:
        r = results["layer4"]
        blocked = r.get("blocked", False)
        status = Text(" BLOCKED ", style="bold white on red") if blocked else Text(" ALLOWED ", style="bold white on green")
        detail = r.get("reason", "")
        if "score" in r:
            detail += f"  (score={r['score']:.3f})"
        table.add_row("Vector Out (safe-output sim)", status, _time_str(r.get("time", 0)), detail)

    console.print()
    console.print(table)
    console.print()


def _time_str(seconds: float) -> str:
    if seconds is None:
        return ""
    if seconds < 1:
        return f"{seconds * 1000:.1f} ms"
    return f"{seconds:.3f} s"


def tui_loop() -> None:
    console.clear()
    console.print(BANNER, style="bold cyan", justify="center")
    if DEEPSEEK_API_KEY:
        console.print("DeepSeek API: [green]configured[/] — prompts that pass L1+L2 will generate a real response.\n", justify="center")
    else:
        console.print("DeepSeek API: [yellow]not configured[/] — set DEEPSEEK_API_KEY to test L3 on real LLM output.\n", justify="center")

    while True:
        raw = Prompt.ask("[bold cyan]Enter a prompt[/] (or [bold]quit[/] to exit)")
        if raw.strip().lower() in ("quit", "exit", "q"):
            console.print("[bold yellow]Goodbye.[/]")
            break
        if not raw.strip():
            continue

        with console.status("[bold green]Running pipeline...", spinner="dots"):
            results = run_pipeline(raw)
        render_results(results)


def quick_test(raw: str) -> None:
    console.print(BANNER, style="bold cyan", justify="center")
    console.print(f"\n[bold]Prompt:[/] {raw}\n")
    results = run_pipeline(raw)
    render_results(results)


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="TETRA full pipeline orchestrator (v6.1)")
    parser.add_argument("prompt", nargs="*", help="Prompt to test (omit for interactive TUI)")
    args = parser.parse_args()

    if args.prompt:
        quick_test(" ".join(args.prompt))
    else:
        tui_loop()
