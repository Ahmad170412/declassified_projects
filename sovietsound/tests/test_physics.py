import numpy as np
import pytest

from sovietsound import doppler


def test_ideal_curve_limits_and_symmetry():
    c = 340.0
    f0, v, d, t0 = 130.0, 112.0, 3460.0, 1000.0
    t = np.linspace(t0 - 500, t0 + 500, 2001)
    f = doppler.ideal_curve(t, f0, v, d, t0, c=c)
    assert np.nanmax(f) == pytest.approx(f0 * c / (c - v), rel=1e-3)
    assert np.nanmin(f) == pytest.approx(f0 * c / (c + v), rel=1e-3)
    # monotonically decreasing
    assert np.all(np.diff(f[np.isfinite(f)]) <= 1e-9)
    # at the *heard* CPA (t0 + d/c) the frequency equals f0
    assert doppler.ideal_curve([t0 + d / c], f0, v, d, t0, c=c)[0] == pytest.approx(f0, rel=1e-4)


def test_endpoints_invert():
    c = 340.0
    f0, v = 131.5, 112.0
    fpre, fpost = f0 * c / (c - v), f0 * c / (c + v)
    f0b, vb = doppler.ideal_curve_params_from_endpoints(fpre, fpost, c=c)
    assert f0b == pytest.approx(f0) and vb == pytest.approx(v)


def test_trajectory_curve_matches_closed_form_for_straight_pass():
    c = 340.0
    f0, v, d, t0 = 130.0, 100.0, 3000.0, 500.0
    te = np.arange(0, 1000, 1.0)
    # straight east-bound pass with CPA slant distance d (altitude 1800, lateral 2400)
    pos = np.stack([v * (te - t0), np.full_like(te, 2400.0), np.full_like(te, 1800.0)], -1)
    obs = np.zeros(3)
    tobs, f, r = doppler.curve_from_trajectory(te, pos, obs, f0=f0, c=c)
    ref = doppler.ideal_curve(tobs[5:-5], f0, v, d, t0, c=c)
    assert np.nanmax(np.abs(f[5:-5] - ref)) < 0.05


def test_emission_time_delay_shifts_curve_not_just_in_time():
    """Plotting f against emission time (the naive method) differs from plotting
    it against observation time by more than a pure time shift."""
    c = 340.0
    f0, v, d, t0 = 130.0, 110.0, 3000.0, 500.0
    te = np.arange(0, 1000, 0.5)
    pos = np.stack([v * (te - t0), np.full_like(te, 2000.0), np.full_like(te, 2236.0)], -1)
    tobs, f, r = doppler.curve_from_trajectory(te, pos, np.zeros(3), f0=f0, c=c)
    tq = np.arange(300, 700, 0.5)
    right = np.interp(tq, tobs, f)
    best = min(np.max(np.abs(np.interp(tq - s, te, f) - right)) for s in np.arange(0, 20, 0.25))
    assert best > 0.5


def test_cpa_from_trajectory():
    te = np.arange(0, 600, 1.0)
    pos = np.stack([100.0 * (te - 300), np.full_like(te, 3000.0), np.full_like(te, 1000.0)], -1)
    tcpa, theard, slant, speed = doppler.cpa_from_trajectory(te, pos, np.zeros(3), c=340.0)
    assert tcpa == 300.0
    assert slant == pytest.approx(np.hypot(3000, 1000))
    assert theard == pytest.approx(300 + slant / 340.0)
    assert speed == pytest.approx(100.0)
