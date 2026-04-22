"""
Rich-powered UI primitives for pipeline logs:
phase banners, per-phase row formatters, and the end-of-run summary table.
"""

from __future__ import annotations

from rich.console import Console
from rich.panel import Panel
from rich.table import Table
from rich.text import Text

console = Console()

_PHASE_STYLES: dict[str, str] = {
    "SEARCH": "bold cyan",
    "FETCH":  "bold blue",
    "INGEST": "bold green",
    "DONE":   "bold magenta",
    "ERROR":  "bold red",
}


def _fmt_duration(seconds: float) -> str:
    if seconds < 60:
        return f"{seconds:.1f}s"
    m, s = divmod(int(seconds), 60)
    if m < 60:
        return f"{m}m {s:02d}s"
    h, m = divmod(m, 60)
    return f"{h}h {m:02d}m"


def phase_banner(name: str, subtitle: str = "") -> None:
    """Print a boxed phase header. Use between pipeline phases."""
    style = _PHASE_STYLES.get(name, "bold white")
    title = Text(f" PHASE — {name} ", style=style)
    body = Text(subtitle, style="dim") if subtitle else Text("")
    console.print(Panel(body, title=title, border_style=style, expand=True))


def _phase_tag(name: str) -> Text:
    style = _PHASE_STYLES.get(name, "white")
    return Text(f"{name:<6}", style=style)


def _row(phase: str, message: Text | str) -> None:
    line = Text()
    line.append(_phase_tag(phase))
    line.append("  ")
    if isinstance(message, str):
        line.append(message)
    else:
        line.append_text(message)
    console.print(line)


def search_row(
    idx: int,
    total: int,
    keyword: str,
    found: int,
    new: int,
    available: int,
    duration: float,
) -> None:
    msg = Text()
    msg.append(f"[{idx:02d}/{total:02d}] ", style="dim")
    msg.append(f"{keyword:<28}", style="bold white")
    msg.append(f"  {found:>4} found", style="white")
    msg.append(f"  {new:>4} new", style="green" if new else "dim")
    msg.append(f"  {available:>6} avail", style="dim")
    msg.append(f"  {_fmt_duration(duration):>7}", style="yellow")
    _row("SEARCH", msg)


def search_error(idx: int, total: int, keyword: str, error: str) -> None:
    msg = Text()
    msg.append(f"[{idx:02d}/{total:02d}] ", style="dim")
    msg.append(f"{keyword:<28}", style="bold white")
    msg.append(f"  {error}", style="red")
    _row("ERROR", msg)


def fetch_progress(
    fetched: int,
    total: int,
    ok: int,
    failed: int,
    duration: float,
) -> None:
    pct = (fetched / total * 100) if total else 0.0
    msg = Text()
    msg.append(f"[{fetched:>5}/{total:<5}] ", style="dim")
    msg.append(f"{pct:5.1f}%", style="bold white")
    msg.append(f"   ok ", style="dim")
    msg.append(f"{ok:>5}", style="green")
    msg.append("   fail ", style="dim")
    msg.append(f"{failed:>4}", style="red" if failed else "dim")
    msg.append(f"   elapsed {_fmt_duration(duration)}", style="yellow")
    _row("FETCH", msg)


def ingest_row(
    batch_num: int,
    total_batches: int,
    size: int,
    status: int,
    duration_ms: float,
) -> None:
    msg = Text()
    msg.append(f"batch [{batch_num:02d}/{total_batches:02d}]  ", style="dim")
    msg.append(f"{size:>4} jobs", style="white")
    ok = 200 <= status < 300
    msg.append(f"   {status}", style="green" if ok else "red")
    msg.append(f"   {duration_ms:>6.0f}ms", style="yellow")
    _row("INGEST", msg)


def ingest_error(batch_num: int, error: str) -> None:
    msg = Text()
    msg.append(f"batch [{batch_num:02d}]  ", style="dim")
    msg.append(error, style="red")
    _row("ERROR", msg)


def summary_table(
    keywords: int,
    urls_found: int,
    jobs_fetched: int,
    jobs_failed: int,
    batches_ingested: int,
    search_time: float,
    fetch_time: float,
    ingest_time: float,
    total_time: float,
) -> None:
    table = Table(
        title=Text("Pipeline Summary", style="bold magenta"),
        title_justify="left",
        header_style="bold white on grey23",
        border_style="magenta",
        show_lines=False,
        expand=False,
    )
    table.add_column("Phase",   style="cyan", no_wrap=True)
    table.add_column("Items",   justify="right")
    table.add_column("Success", justify="right", style="green")
    table.add_column("Failed",  justify="right", style="red")
    table.add_column("Time",    justify="right", style="yellow")

    table.add_row(
        "Search",
        str(keywords),
        str(keywords),
        "0",
        _fmt_duration(search_time),
    )
    table.add_row(
        "Fetch details",
        str(urls_found),
        str(jobs_fetched),
        str(jobs_failed),
        _fmt_duration(fetch_time),
    )
    table.add_row(
        "Ingest batches",
        str(batches_ingested),
        str(batches_ingested),
        "0",
        _fmt_duration(ingest_time),
    )
    table.add_section()
    table.add_row(
        Text("TOTAL", style="bold"),
        "",
        "",
        "",
        Text(_fmt_duration(total_time), style="bold yellow"),
    )

    console.print()
    console.print(table)
    console.print()
