# API reference

This is a concise index of the public names exported from the `sovietsound` package. Full docstrings are in the source; run `help(sovietsound.module)` or read the `.py` files.

```python
from sovietsound import audio, doppler, tracks, search, geo, terrain, metadata, adsb, fetch, pipeline, score, verdict, cli
```

## `sovietsound.audio`

- `load_audio(path: str | Path, sr: int = 4000) -> tuple[np.ndarray, int]`
- `Spectrogram` dataclass: `t` (frame times), `f` (bin frequencies), `S` (whitened power dB)

## `sovietsound.doppler`

- `speed_of_sound(temp_c: float = 15.0) -> float`
- `observed_frequency(f0, range_rate, c)`
- `ideal_curve(t_obs, f0, v, d_cpa, t_cpa, c=None, span=600.0, n=4001)`
- `curve_from_trajectory(t_obs, f0, trajectory, c=None)`

## `sovietsound.tracks`

- `EventFit` dataclass: `t_cpa`, `t_cpa_emit`, `f0`, `v`, `d`, `t_start`, `t_end`, `score`, `f_pre`, `f_post`, `burst`
- `burst_mask(sp: Spectrogram, smooth_s=10.0, n_sigma=3.0) -> np.ndarray`
- `detect_events(sp: Spectrogram, ...) -> list[EventFit]`
- `fit_event(sp: Spectrogram, t_start, t_end, burst) -> EventFit`

## `sovietsound.search`

- `day_index(date, bbox, alt_max, t_range, bucket_s, ...) -> DayIndex`
- `join_pairs(idx: DayIndex, ev1: EventFit, ev2: EventFit, ...) -> list[Candidate]`
- `ground_points_in_lens(pair, ...) -> np.ndarray`
- `score_candidates(candidates, events, sp, ...) -> pd.DataFrame`
- `refine_winner(winner, events, sp, ...) -> pd.DataFrame`

## `sovietsound.geo`

- `lla_to_ecef(lat_deg, lon_deg, alt_m) -> np.ndarray`
- `enu_rotation(lat0_deg, lon0_deg) -> np.ndarray`
- `lla_to_enu(lat_deg, lon_deg, alt_m, lat0_deg, lon0_deg, alt0_m=0.0) -> np.ndarray`

## `sovietsound.terrain`

- `Terrain(zoom=12, cache=None)`
- `Terrain.elevation(lat, lon) -> float`

## `sovietsound.metadata`

- `get_creation_time(path: str | Path) -> datetime | None`
- `parse_timestamp(raw: str) -> datetime | None`

## `sovietsound.adsb`

- `Trace` dataclass: `icao24`, `lat`, `lon`, `alt`, `t`, `callsign`, `typecode`, `engclass`
- `parse_trace_bytes(data: bytes) -> Iterator[Trace]`
- `in_bbox(trace: Trace, bbox: tuple) -> bool`
- `save_traces(traces, path: Path)`
- `load_traces(path: Path) -> list[Trace]`

## `sovietsound.fetch`

- `release_asset_urls(date: str, pod: str = "planes-readsb-prod-0") -> list[str]`
- `fetch_day(date: str, bbox: tuple, alt_max: float, t_range: tuple, bucket_s: int, cache: Path, progress: Callable) -> DayIndex`

## `sovietsound.pipeline`

- `cache_dir() -> Path`
- `index_cache_key(date, bbox, alt_max, t_range, bucket_s) -> str`
- `candidate_cache_key(key, ev1, ev2, mode, ridge_tol, score_mode) -> str`

## `sovietsound.score`

- `EventWindow` dataclass
- `score_event(event: EventFit, sp: Spectrogram, mode="brightness") -> float`
- `ridge_score(event: EventFit, sp: Spectrogram) -> float`

## `sovietsound.verdict`

- `Verdict` dataclass: `verdict`, `p_value`, `gap`, `m_est`, `k_used`
- `judge_winner(scores: pd.Series, winner_idx: int, shared_mask: pd.Series) -> Verdict`

## `sovietsound.cli`

- `main()` — entry point; see [Usage](usage.md)
