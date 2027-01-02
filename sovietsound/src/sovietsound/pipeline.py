"""Light fetch + index + refine for SovietSound geolocation (narrowed and cached)."""
from __future__ import annotations

import hashlib
import os
import time
from pathlib import Path

import numpy as np
import pandas as pd

from .adsb import AircraftTypes, save_traces
from .fetch import fetch_day


def cache_dir() -> Path:
    """Where day indexes / candidate tables are cached. Override with SOVIETSOUND_CACHE."""
    p = Path(os.environ.get("SOVIETSOUND_CACHE", Path.home() / ".cache" / "sovietsound"))
    p.mkdir(parents=True, exist_ok=True)
    return p


def _digest(parts) -> str:
    return hashlib.sha1(repr(parts).encode("utf-8")).hexdigest()[:16]


def index_cache_key(date, bbox, alt_max, t_range, bucket_s) -> str:
    """Stable name for a narrowed day index: same inputs reuse the same file."""
    raw = (date, tuple(round(float(x), 4) for x in bbox),
           None if alt_max is None else round(float(alt_max), 1),
           None if t_range is None else tuple(round(float(x), 1) for x in t_range),
           round(float(bucket_s), 3))
    return f"index_{date}_{_digest(raw)}.npz"


def candidates_cache_path(date, bbox, t_lo, t_hi, t_cpa1, t_cpa2) -> Path:
    """Stable path for a candidate table: same index window and events reuse it."""
    raw = (date, tuple(round(float(x), 4) for x in bbox), round(float(t_lo), 1),
           round(float(t_hi), 1), round(float(t_cpa1), 1), round(float(t_cpa2), 1))
    return cache_dir() / f"cands_{date}_{_digest(raw)}.npz"


def fetch(date, out_path=None, bbox=None, alt_max=None, t_range=None, prop_only=True,
          origin=None, traces_path=None, bucket_s=10.0, progress=None, cache=True):
    """Fetch (or load from cache) a narrowed day index.

    The narrow set -- bbox, altitude cap, time range, prop-only, bucket size -- fully
    determines the index, so a repeat geolocate on the same inputs reuses the cached .npz
    instead of re-streaming the 4 GB archive.
    """
    from .search import DayIndex

    bbox = tuple(bbox) if bbox is not None else (-90.0, 90.0, -180.0, 180.0)
    t_range = None if t_range is None else (float(t_range[0]), float(t_range[1]))

    target = Path(out_path) if out_path else (cache_dir() / index_cache_key(date, bbox, alt_max, t_range, bucket_s) if cache else None)
    if cache and target is not None and target.exists():
        if progress:
            progress(0, 0)
        return DayIndex.load(target)

    t0 = time.time()
    traces = fetch_day(date, bbox, alt_max=alt_max, t_range=t_range, progress=progress)
    if prop_only:
        types = AircraftTypes()
        traces = [t for t in traces if types.is_prop(t.typ)]
    if not traces:
        raise ValueError(
            f"no propeller flights in that box/window on {date}. Widen the region, "
            "the time window, or the altitude cap, or check the date."
        )
    if traces_path:
        save_traces(traces, traces_path)

    o = origin or (None, None)
    idx = DayIndex.build(traces, o[0], o[1], bucket_s=bucket_s)
    if target is not None:
        target.parent.mkdir(parents=True, exist_ok=True)
        # np.savez appends .npz unless the path already ends with it, so keep that suffix
        tmp = target.with_name(target.name[:-4] + ".part.npz" if target.name.endswith(".npz") else target.name + ".part.npz")
        idx.save(tmp)
        os.replace(tmp, target)
    return idx


def best_per_pair(res: pd.DataFrame) -> pd.DataFrame:
    """One row per flight pair (its best point), best pair first."""
    return res.sort_values("score", ascending=False).drop_duplicates(["seg1", "seg2"]).reset_index(drop=True)


def refine(sp, ev1, ev2, idx, res_row, spacing_m=50.0, half_m=600.0, harmonics=(1, 1),
           elevation=None, c=None, extra=None, extra_harmonics=None,
           score_mode="brightness", max_range_m=12000.0, log=print) -> pd.DataFrame:
    """Fine grid around one search result row (seg1, seg2, lat, lon, t_heard1, shift).

    `extra` events are each matched to one flight at the row's point (pick_flight), then
    scored at every fine point with the same shift, so all events sit on one clock. A low
    lateral pass pins the position far better than a high overhead one."""
    from .doppler import speed_of_sound
    from .geo import lla_to_enu
    from .score import EventWindow, locked_score, modelled_curve
    from .search import F0_SCALES, Grid, pick_flight

    c = speed_of_sound() if c is None else c
    extra = list(extra or [])
    extra_harmonics = list(extra_harmonics or [1] * len(extra))
    lat, lon = float(res_row.lat), float(res_row.lon)
    dlat = half_m / 111320.0
    dlon = half_m / (111320.0 * np.cos(np.radians(lat)))
    g = Grid.make(lat - dlat, lat + dlat, lon - dlon, lon + dlon, spacing_m, elevation)
    seg1, seg2 = idx.segs[int(res_row.seg1)], idx.segs[int(res_row.seg2)]
    w1 = EventWindow.from_fit(sp, ev1, harmonics[0], mode=score_mode)
    w2 = EventWindow.from_fit(sp, ev2, harmonics[1], mode=score_mode)
    el0 = float(elevation(np.array([lat]), np.array([lon]))[0]) if elevation is not None else 0.0
    obs0 = lla_to_enu(lat, lon, el0, idx.lat0, idx.lon0)
    t0_map0 = ev1.t_cpa - float(res_row.t_heard1)
    xsegs, xwins = [], []
    for ev, h in zip(extra, extra_harmonics):
        w = EventWindow.from_fit(sp, ev, h, mode=score_mode)
        k, sc = pick_flight(idx, w, obs0, t0_map0, float(res_row["shift"]), c, max_range_m)
        if k < 0:
            raise ValueError(f"no flight near the candidate at the extra event at {ev.t_cpa:.0f} s")
        log(f"extra event at {ev.t_cpa:.0f} s: {idx.segs[k].icao} (score {sc:.2f} at the candidate)")
        xsegs.append(idx.segs[k])
        xwins.append(w)
    obs_all = lla_to_enu(g.lat, g.lon, g.elev, idx.lat0, idx.lon0)
    rows = []
    for i in range(len(g)):
        obs = obs_all[i]
        d = np.linalg.norm(seg1.enu - obs, axis=1)
        j = int(np.argmin(d))
        t_heard1 = seg1.t[j] + d[j] / c
        tot, s1, s2, sh = locked_score(w1, w2, seg1, seg2, obs, float(t_heard1), c=c)
        t0_map = ev1.t_cpa - float(t_heard1)
        xs = []
        for seg, w in zip(xsegs, xwins):
            to, r = modelled_curve(seg, obs, c)
            xs.append(float(w.sweep_scores(to + t0_map, r, [sh], F0_SCALES).max()))
        rows.append((g.lat[i], g.lon[i], tot + sum(xs), s1, s2, *xs, sh))
    cols = ["lat", "lon", "score", "s1", "s2"] + [f"s{k + 3}" for k in range(len(extra))] + ["shift"]
    out = pd.DataFrame(rows, columns=cols).sort_values("score", ascending=False).reset_index(drop=True)
    out.attrs["extra_icao"] = [s.icao for s in xsegs]
    return out