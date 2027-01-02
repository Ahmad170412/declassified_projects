"""End-to-end synthetic geolocation: two straight flights, synthetic audio, day index.

detect must find both events, fit must recover their speeds, and the search must rank the
true observer first. Also covers the narrowed index cache (same inputs reuse the file).
"""
import numpy as np

from sovietsound import audio, doppler, pipeline, search, tracks
from sovietsound.adsb import Trace
from sovietsound.geo import enu_to_lla, haversine_m


def _synth_trace(icao, t, enu, lat0, lon0, gs):
    lat, lon, alt = enu_to_lla(enu[:, 0], enu[:, 1], enu[:, 2], lat0, lon0)
    return Trace(icao, None, "C172", "synthetic", t, lat, lon, alt,
                 np.full_like(t, gs), np.zeros(len(t), bool))


def _scene(c=340.0):
    lat0, lon0 = 40.8765, -73.525
    T0 = 1_700_000_000.0
    t1 = T0 + np.arange(0, 900, 5.0)
    enu1 = np.stack([110.0 * (t1 - (T0 + 300)), np.full_like(t1, 2500.0), np.full_like(t1, 1500.0)], -1)
    t2 = T0 + np.arange(900, 1800, 5.0)
    tau = t2 - (T0 + 1220)
    enu2 = np.stack([3000.0 + 0.1 * tau**2, 95.0 * tau, np.full_like(t2, 1200.0)], -1)
    traces = [_synth_trace("aaa001", t1, enu1, lat0, lon0, 110 / 0.5144),
              _synth_trace("aaa002", t2, enu2, lat0, lon0, 95 / 0.5144)]
    return traces, lat0, lon0, T0, c


def _synthetic_audio(idx, T0, c=340.0, sr=4000, dur=1800):
    """The audio a listener at the origin hears from the two flights."""
    obs = np.zeros(3)
    tt = np.arange(0, dur, 1 / sr)
    x = 0.4 * np.random.default_rng(1).standard_normal(len(tt)).astype(np.float32)
    for seg, f0 in zip(idx.segs, (120.0, 130.0)):
        to, ratio, _ = doppler.curve_from_trajectory(seg.t, seg.enu, obs, f0=1.0, c=c)
        finst = np.interp(tt + T0, to, ratio, left=np.nan, right=np.nan) * f0
        m = np.isfinite(finst)
        ph = 2 * np.pi * np.cumsum(np.nan_to_num(finst, nan=0.0)) / sr
        x[m] += 0.05 * np.sin(ph[m])
    return audio.compute_spectrogram(x, sr, nperseg=8192, hop_s=0.5, fmin=60, fmax=300,
                                     whiten_window_s=None)


def test_true_observer_ranks_first():
    traces, lat0, lon0, T0, c = _scene()
    idx = search.DayIndex.build(traces, lat0, lon0)
    assert [s.icao for s in idx.segs] == ["aaa001", "aaa002"]
    sp = _synthetic_audio(idx, T0, c=c)

    found = tracks.detect_events(sp, 90, 180, c=c, top=4, refine=False, workers=1)
    cpas = sorted(e.t_cpa for e in found[:2])
    assert abs(cpas[0] - (300 + 2500 / c)) < 15, [e.t_cpa for e in found]
    assert abs(cpas[1] - (1220 + 3000 / c)) < 15, [e.t_cpa for e in found]

    ev1 = tracks.fit_event(sp, 230, 400, 90, 170, c=c)
    ev2 = tracks.fit_event(sp, 1150, 1310, 100, 180, c=c)
    assert abs(ev1.v - 110) < 25 and abs(ev2.v - 95) < 25

    res = search.run_search(sp, ev1, ev2, idx, c=c, workers=1, silence_d_m=None, log=lambda m: None)
    assert len(res) > 0
    best = res.iloc[0]
    assert best.icao1 == "aaa001" and best.icao2 == "aaa002"
    assert haversine_m(best.lat, best.lon, lat0, lon0) < 600.0


def test_index_cache_round_trip(tmp_path):
    """The same narrow inputs reuse the cached index; a change makes a new file."""
    traces, lat0, lon0, _, _ = _scene()
    idx = search.DayIndex.build(traces, lat0, lon0)
    p = tmp_path / "day.npz"
    idx.save(p)
    back = search.DayIndex.load(p)
    assert [s.icao for s in back.segs] == [s.icao for s in idx.segs]
    assert np.allclose(back.t, idx.t)
    assert back._trees == {} and back._slla is None      # caches survive pickling as empty
    assert pipeline.index_cache_key("2026-01-02", (1, 2, 3, 4), 10000, (5, 6), 10) != \
        pipeline.index_cache_key("2026-01-02", (1, 2, 3, 4), 9000, (5, 6), 10)


def test_refine_improves_the_winner():
    """The fine grid around the search's winner gets closer than the 200 m lattice."""
    traces, lat0, lon0, T0, c = _scene()
    idx = search.DayIndex.build(traces, lat0, lon0)
    sp = _synthetic_audio(idx, T0, c=c)
    ev1 = tracks.fit_event(sp, 230, 400, 90, 170, c=c)
    ev2 = tracks.fit_event(sp, 1150, 1310, 100, 180, c=c)
    res = search.run_search(sp, ev1, ev2, idx, c=c, workers=1, silence_d_m=None, log=lambda m: None)
    row = pipeline.best_per_pair(res).iloc[0]
    coarse = haversine_m(row.lat, row.lon, lat0, lon0)

    fine = pipeline.refine(sp, ev1, ev2, idx, row, half_m=400.0, spacing_m=100.0, c=c,
                           log=lambda m: None)
    b = fine.iloc[0]
    assert len(fine) > 1
    assert fine.score.iloc[0] >= fine.score.iloc[-1]
    assert haversine_m(b.lat, b.lon, lat0, lon0) <= coarse + 1e-6


def test_refine_with_extra_event_sums_scores():
    traces, lat0, lon0, T0, c = _scene()
    idx = search.DayIndex.build(traces, lat0, lon0)
    sp = _synthetic_audio(idx, T0, c=c)
    ev1 = tracks.fit_event(sp, 230, 400, 90, 170, c=c)
    ev2 = tracks.fit_event(sp, 1150, 1310, 100, 180, c=c)
    res = search.run_search(sp, ev1, ev2, idx, c=c, workers=1, silence_d_m=None, log=lambda m: None)
    row = pipeline.best_per_pair(res).iloc[0]

    fine = pipeline.refine(sp, ev1, ev2, idx, row, half_m=300.0, spacing_m=150.0, c=c,
                           extra=[ev2], log=lambda m: None)
    assert fine.attrs["extra_icao"] == ["aaa002"]
    assert np.allclose(fine.s3, fine.s2)
    assert np.allclose(fine.score, fine.s1 + fine.s2 + fine.s3)


def test_no_flights_is_a_friendly_error(monkeypatch):
    monkeypatch.setattr(pipeline, "fetch_day", lambda *a, **k: [])
    try:
        pipeline.fetch("2026-01-02", None, bbox=(1, 2, 3, 4), prop_only=False, cache=False)
    except ValueError as exc:
        assert "no propeller flights" in str(exc)
    else:
        raise AssertionError("expected ValueError")