"""SovietSound: interactive CLI that turns a recording into raw Doppler numbers."""
from __future__ import annotations

import os
import warnings
from pathlib import Path

warnings.filterwarnings("ignore", message=".*doesn't match a supported version.*")

# One BLAS thread per process: detect runs a process per core.
for _v in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "VECLIB_MAXIMUM_THREADS"):
    os.environ.setdefault(_v, "1")

from rich.console import Console
from rich.prompt import Prompt
from rich.table import Table
from rich.theme import Theme

THEME = Theme(
    {
        "primary": "bold red",
        "accent": "bold yellow",
        "muted": "dim",
        "error": "bold red",
    }
)

console = Console(theme=THEME)

VERSION = "0.1.0"

_LAST = {"sp": None, "evs": None, "path": None, "idx": None, "res": None}


BANNER = r"""[bold red]███████╗ ██████╗ ██╗   ██╗██╗███████╗████████╗███████╗ ██████╗ ██╗   ██╗███╗   ██╗██████╗
██╔════╝██╔═══██╗██║   ██║██║██╔════╝╚══██╔══╝██╔════╝██╔═══██╗██║   ██║████╗  ██║██╔══██╗
███████╗██║   ██║██║   ██║██║█████╗     ██║   ███████╗██║   ██║██║   ██║██╔██╗ ██║██║  ██║
╚════██║██║   ██║╚██╗ ██╔╝██║██╔══╝     ██║   ╚════██║██║   ██║██║   ██║██║╚██╗██║██║  ██║
███████║╚██████╔╝ ╚████╔╝ ██║███████╗   ██║   ███████║╚██████╔╝╚██████╔╝██║ ╚████║██████╔╝
╚══════╝ ╚═════╝   ╚═══╝  ╚═╝╚══════╝   ╚═╝   ╚══════╝ ╚═════╝  ╚══════╝ ╚═╝  ╚═══╝╚══════╝[/bold red]

[accent]v{version}[/accent]  [muted]Acoustic geolocation from aircraft Doppler tones.[/muted]"""


def banner() -> None:
    console.print(BANNER.format(version=VERSION), width=120)


def process_recording(
    path,
    f_lo: float = 60.0,
    f_hi: float = 400.0,
    top: int = 10,
    harmonics: int = 1,
    window_s: float = 240.0,
    step_s: float = 120.0,
    save_spec: str | None = None,
):
    """Compute the spectrogram and detect Doppler events; return the EventFit list."""
    from .audio import compute_spectrogram, load_audio
    from .tracks import detect_events

    from rich.progress import BarColumn, Progress, SpinnerColumn, TextColumn, TimeElapsedColumn

    with console.status("[accent]decoding audio...[/accent]", spinner="dots"):
        x, sr = load_audio(path)
    console.print(f"[muted]spectrogram: {len(x) / sr:.0f} s at {sr} Hz[/muted]")

    with console.status("[accent]building spectrogram...[/accent]", spinner="dots"):
        sp = compute_spectrogram(x, sr, fmin=f_lo, fmax=f_hi)
    if save_spec:
        sp.save(save_spec)
        console.print(f"[muted]saved spectrogram -> {save_spec}[/muted]")

    import numpy as np
    starts = np.arange(sp.t[0], max(sp.t[-1] - window_s, sp.t[0]) + 1e-9, step_s)
    nwin = len(starts)
    console.print(f"[muted]scanning {nwin} windows for Doppler events in {f_lo:.0f}-{f_hi:.0f} Hz...[/muted]")

    with Progress(
        SpinnerColumn(),
        TextColumn("[accent]{task.description}[/accent]"),
        BarColumn(bar_width=40),
        TextColumn("{task.completed}/{task.total}"),
        TimeElapsedColumn(),
        console=console,
    ) as progress:
        task = progress.add_task("detecting", total=nwin)

        def _cb(k, n):
            progress.update(task, completed=k, total=n)

        evs = detect_events(
            sp, f_lo, f_hi, harmonics=harmonics, top=top, window_s=window_s, step_s=step_s,
            progress=_cb,
        )

    table = Table(title=f"Detected Doppler events (top {top})", header_style="accent")
    table.add_column("#", justify="right", style="muted")
    table.add_column("t_cpa (s)", justify="right")
    table.add_column("f0 (Hz)", justify="right")
    table.add_column("v (m/s)", justify="right")
    table.add_column("d (m)", justify="right")
    table.add_column("score", justify="right")
    table.add_column("burst", justify="right")

    for i, e in enumerate(evs, 1):
        table.add_row(
            str(i),
            f"{e.t_cpa:.1f}",
            f"{e.f0:.1f}",
            f"{e.v:.0f}",
            f"{e.d:.0f}",
            f"{e.score:.2f}",
            f"{e.burst:.2f}",
        )
    console.print(table)
    console.print(f"[muted]{len(evs)} events found.[/muted]")
    _LAST["sp"] = sp
    _LAST["evs"] = evs
    _LAST["path"] = path
    _LAST["idx"] = None
    _LAST["res"] = None
    return evs


def _ask_path() -> str | None:
    raw = Prompt.ask("[accent]Recording file path[/accent]").strip()
    if not raw:
        return None
    p = Path(raw).expanduser()
    if not p.is_file():
        console.print(f"[error]file not found: {p}[/error]")
        return None
    return str(p)


import math


def _parse_region(text: str):
    """Return (bbox_tuple, label) or None."""
    t = text.strip()
    low = t.lower()
    if low in ("conus", "usa", "us"):
        return (24.0, 50.0, -125.0, -66.0), "conus"
    if low in ("world", "global"):
        return (-90.0, 90.0, -180.0, 180.0), "world"
    parts = t.split()
    # lat lon radius_km
    nums = None
    if len(parts) == 3:
        nums = parts
    elif len(parts) == 4:
        nums = parts[1:]
    if nums is not None:
        try:
            lat, lon, r = float(nums[0]), float(nums[1]), float(nums[2])
            dlat = r / 111.32
            dlon = r / (111.32 * math.cos(math.radians(lat)))
            return (lat - dlat, lat + dlat, lon - dlon, lon + dlon), f"{lat:.3f},{lon:.3f} r={r}km"
        except ValueError:
            pass
    # place name -> Nominatim
    try:
        import requests
        r = requests.get(
            "https://nominatim.openstreetmap.org/search",
            params={"q": t, "format": "json", "limit": 1},
            headers={"User-Agent": "SovietSound/0.1"},
            timeout=15,
        )
        data = r.json()
        if data:
            bb = data[0]["boundingbox"]  # [south, north, west, east]
            return (float(bb[0]), float(bb[1]), float(bb[2]), float(bb[3])), data[0].get("display_name", t)
    except Exception:
        pass
    return None


def geolocate_last() -> None:
    from datetime import datetime, timezone
    import math

    sp = _LAST.get("sp")
    evs = _LAST.get("evs")
    path = _LAST.get("path")
    if sp is None or not evs or len(evs) < 2:
        console.print("[error]process a recording with at least 2 events first.[/error]")
        return

    console.print(f"[muted]geolocating {len(evs)} detected events from {path}[/muted]")

    # 1. recording start (UTC)
    from .metadata import extract_start_time, format_start_time
    suggested = extract_start_time(path) if path else None
    if suggested is not None:
        console.print(f"[muted]metadata suggests start: {format_start_time(suggested)}[/muted]")
    raw = Prompt.ask("[accent]Recording start (UTC, YYYY-MM-DD HH:MM:SS)[/accent]",
                     default=format_start_time(suggested).replace(" UTC", "") if suggested else "")
    try:
        dt = datetime.fromisoformat(raw.strip().replace("Z", "+00:00"))
    except ValueError:
        # try space separator
        try:
            dt = datetime.strptime(raw.strip(), "%Y-%m-%d %H:%M:%S")
        except ValueError:
            console.print("[error]could not parse start time.[/error]")
            return
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    start_unix = dt.timestamp()

    # 2. events to use
    idx_raw = Prompt.ask("[accent]Events to use (comma indices, min 2)[/accent]", default="1,2")
    try:
        chosen = [int(x.strip()) - 1 for x in idx_raw.split(",") if x.strip()]
    except ValueError:
        console.print("[error]invalid indices.[/error]")
        return
    if len(chosen) < 2 or any(i < 0 or i >= len(evs) for i in chosen):
        console.print("[error]need at least 2 valid event indices.[/error]")
        return
    sel_evs = [evs[i] for i in chosen]
    ev1, ev2 = sel_evs[0], sel_evs[1]
    extra = sel_evs[2:]

    # 3. region
    reg_raw = Prompt.ask("[accent]Region (center lat lon radius_km | place name | conus/world)[/accent]", default="conus")
    parsed = _parse_region(reg_raw)
    if parsed is None:
        console.print("[error]could not resolve region.[/error]")
        return
    bbox, label = parsed
    console.print(f"[muted]region: {label} -> bbox {bbox}[/muted]")

    # 4. max altitude
    alt_raw = Prompt.ask("[accent]Max flight altitude m (blank = 10000)[/accent]", default="10000")
    alt_max = float(alt_raw) if alt_raw.strip() else 10000.0

    # 5. known location
    kp_raw = Prompt.ask("[accent]Known location lat lon (blank = search)[/accent]", default="")
    known_pt = None
    if kp_raw.strip():
        try:
            la, lo = (float(x) for x in kp_raw.split())
            known_pt = (la, lo)
        except ValueError:
            console.print("[error]invalid point.[/error]")
            return

    # 6. time window
    tw_raw = Prompt.ask("[accent]Time window around events, minutes (blank = 10)[/accent]", default="10")
    try:
        tw_min = float(tw_raw) if tw_raw.strip() else 10.0
    except ValueError:
        console.print("[error]invalid window.[/error]")
        return
    tw_s = tw_min * 60.0

    # 7. scoring options
    score_mode = Prompt.ask("[accent]Score mode[/accent]", choices=["brightness", "ridge"], default="brightness")
    harm_raw = Prompt.ask("[accent]Harmonics per event (e.g. 2 1)[/accent]", default=" ".join(["1"] * len(sel_evs)))
    try:
        harm_vals = [int(x) for x in harm_raw.split()]
        if len(harm_vals) < 2:
            harm_vals += [1] * (2 - len(harm_vals))
    except ValueError:
        console.print("[error]harmonics must be integers.[/error]")
        return
    harm = harm_vals + [1] * max(0, len(sel_evs) - len(harm_vals))

    # 8. terrain (DEM) -- sharpens slant distances
    dem_raw = Prompt.ask("[accent]Use terrain elevation (DEM)? [Y/n][/accent]", choices=["y", "n"], default="y")
    elevation = None
    if dem_raw == "y":
        from .terrain import Terrain, TerrainUnavailable
        try:
            with console.status("[accent]loading terrain tiles...[/accent]", spinner="dots"):
                terrain = Terrain(zoom=9)
                elevation = terrain.elevation
        except TerrainUnavailable as exc:
            console.print(f"[error]terrain unavailable ({exc}); continuing without DEM[/error]")
            elevation = None

    # absolute CPA times
    cpa_times = [start_unix + e.t_cpa for e in sel_evs]
    t_lo = min(cpa_times) - tw_s
    t_hi = max(cpa_times) + tw_s

    # fetch (cached: the same date/bbox/alt/window reuses the day index)
    from .fetch import FetchError
    from .pipeline import cache_dir, candidates_cache_path, fetch
    from rich.progress import Progress, SpinnerColumn, TextColumn, BarColumn, TimeElapsedColumn

    console.print(f"[muted]flights: bbox={bbox}, alt<={alt_max:.0f} m, window {t_lo:.0f}-{t_hi:.0f}[/muted]")
    date_str = dt.strftime("%Y-%m-%d")
    try:
        with Progress(SpinnerColumn(), TextColumn("[accent]{task.description}[/accent]"),
                      BarColumn(bar_width=40), TextColumn("{task.completed} traces"),
                      TimeElapsedColumn(), console=console) as progress:
            task = progress.add_task("flights", total=None)

            def _prog(n, nbytes):
                progress.update(task, completed=n, description=f"flights ({nbytes/1e6:.0f} MB)")

            idx = fetch(date_str, None, bbox=bbox, alt_max=alt_max, t_range=(t_lo, t_hi),
                        prop_only=True, progress=_prog)
    except FetchError as exc:
        console.print(f"[error]{exc}[/error]")
        return
    except ValueError as exc:
        console.print(f"[error]{exc}[/error]")
        return
    except Exception as exc:  # noqa: BLE001 - network/disk: report, don't crash the menu
        console.print(f"[error]fetch failed: {exc}[/error]")
        return
    console.print(f"[muted]index: {len(idx)} flights, cached in {cache_dir()}[/muted]")
    _LAST["idx"] = idx

    # search
    from .search import run_search
    console.print("[muted]running search...[/muted]")
    pts = None
    if known_pt is not None:
        la, lo = known_pt
        el = [float(elevation(np.array([la]), np.array([lo]))[0])] if elevation is not None else [0.0]
        pts = ([la], [lo], el)
    try:
        cand_cache = None if pts is not None else str(
            candidates_cache_path(date_str, bbox, t_lo, t_hi, ev1.t_cpa, ev2.t_cpa))
        res = run_search(sp, ev1, ev2, idx, harmonics=(harm[0], harm[1]), bbox=bbox,
                         points=pts, score_mode=score_mode, workers=None,
                         elevation=elevation, cand_cache=cand_cache)
    except Exception as exc:  # noqa: BLE001 - keep the menu alive on search failure
        console.print(f"[error]search failed: {exc}[/error]")
        return
    _LAST["res"] = res

    # print top results
    from .verdict import best_per_pair, verdict
    if not len(res):
        console.print("[error]no candidate (point, flight pair) rows survived the gates. "
                      "Try widening the region, the time window, or the altitude cap.[/error]")
        return
    console.print(best_per_pair(res).head(10).to_string())
    v = verdict(res)
    color = {"located": "green", "ambiguous": "yellow"}.get(v.verdict, "red")
    console.print(f"[{color}]{v}[/]")

    # optional extra events
    if extra:
        from .search import rescore_with_extra
        console.print(f"[muted]rescoring top pairs with {len(extra)} extra event(s)...[/muted]")
        try:
            res2 = rescore_with_extra(sp, ev1, extra, idx, res, extra_harmonics=harm[2:],
                                       top_pairs=200, score_mode=score_mode, workers=None)
        except Exception as exc:  # noqa: BLE001
            console.print(f"[error]rescoring failed: {exc}[/error]")
            return
        console.print(best_per_pair(res2).head(10).to_string())
        console.print(f"[{color}]{verdict(res2)}[/]")
        res = res2

    # refine the winner on a fine grid
    if Prompt.ask("[accent]Refine the top result on a fine grid? [y/N][/accent]",
                  choices=["y", "n"], default="n") == "y":
        from .pipeline import refine
        sp_raw = Prompt.ask("[accent]Which rank to refine?[/accent]", default="1")
        try:
            rank = max(1, int(sp_raw))
            row = best_per_pair(res).iloc[rank - 1]
        except (ValueError, IndexError):
            console.print("[error]no such rank.[/error]")
            return
        half_raw = Prompt.ask("[accent]Grid half-width m (blank = 600)[/accent]", default="600")
        try:
            half_m = float(half_raw) if half_raw.strip() else 600.0
        except ValueError:
            console.print("[error]invalid half-width.[/error]")
            return
        console.print(f"[muted]refining rank {rank}: {row.icao1}/{row.icao2} near {row.lat:.5f}, {row.lon:.5f}[/muted]")
        try:
            with console.status("[accent]scoring the fine grid...[/accent]", spinner="dots"):
                fine = refine(sp, ev1, ev2, idx, row, half_m=half_m, harmonics=(harm[0], harm[1]),
                              elevation=elevation, extra=extra, extra_harmonics=harm[2:],
                              score_mode=score_mode, log=lambda m: None)
        except Exception as exc:  # noqa: BLE001
            console.print(f"[error]refine failed: {exc}[/error]")
            return
        b = fine.iloc[0]
        console.print(f"[green]peak score {b.score:.2f} at {b.lat:.6f}, {b.lon:.6f}[/green]"
                      + (f"; extra flights {fine.attrs['extra_icao']}" if extra else ""))
        console.print(fine.head(10).to_string())


def _menu() -> None:
    while True:
        banner()
        console.print("[accent][1][/accent] Process recording")
        console.print("[accent][2][/accent] Geolocate last result")
        console.print("[accent][3][/accent] Clear screen")
        console.print("[accent][4][/accent] Exit")
        choice = Prompt.ask("[accent]Select[/accent]", choices=["1", "2", "3", "4"], default="1")
        if choice == "4":
            console.print("[muted]до свидания.[/muted]")
            return
        if choice == "3":
            console.clear()
            continue
        if choice == "2":
            geolocate_last()
            continue
        if choice != "1":
            continue

        path = _ask_path()
        if path is None:
            continue

        band = Prompt.ask("[accent]Frequency band (low high)[/accent]", default="60 400")
        try:
            f_lo, f_hi = (float(x) for x in band.split())
        except ValueError:
            console.print("[error]band must be two numbers, e.g. 60 400[/error]")
            continue

        top_raw = Prompt.ask("[accent]Top events[/accent]", default="10")
        try:
            top = int(top_raw)
        except ValueError:
            console.print("[error]top must be an integer[/error]")
            continue

        save_raw = Prompt.ask(
            "[accent]Save spectrogram path (blank = skip)[/accent]", default=""
        ).strip()
        save_spec = save_raw if save_raw else None

        try:
            process_recording(path, f_lo=f_lo, f_hi=f_hi, top=top, save_spec=save_spec)
        except Exception as exc:  # noqa: BLE001 - CLI must not crash on bad input
            console.print(f"[error]failed: {exc}[/error]")
            continue
        if _LAST.get("evs") and len(_LAST["evs"]) >= 2:
            if Prompt.ask("[accent]Proceed with geolocation? [y/N][/accent]", choices=["y", "n"], default="n") == "y":
                geolocate_last()


def main(argv=None) -> None:
    try:
        _menu()
    except KeyboardInterrupt:
        console.print("\n[muted]interrupted.[/muted]")


if __name__ == "__main__":
    main()