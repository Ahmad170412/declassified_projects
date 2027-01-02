# Architecture

The project is a pipeline of small modules under `src/sovietsound/`. Each module has a single job; the CLI (`src/sovietsound/cli.py`) wires them into the interactive workflow described in [Usage](usage.md).

```text
recording ──▶ audio.py ──▶ spectrogram (whitened, 40-450 Hz band)
                      │
                      ▼
                  tracks.py ──▶ EventFit (CPA time, f0, speed, distance, score, burst)
                      │
                      ▼
search region ──▶ search.py ──▶ candidate ground points in the flight-pair "lenses"
                      │                       │
                      ▼                   score.py + verdict.py (exponential-tail verdict)
                  geo.py (ECEF/ENU) + terrain.py (DEM elevation)
                      │
                      ▼
                  ranked table + verdict
```

## Module overview

| Module | Responsibility |
| --- | --- |
| `audio.py` | Decode a recording with `ffmpeg` into mono float32 at 4 kHz; build a whitened spectrogram of the 40-450 Hz band (median-normalized per bin). |
| `doppler.py` | Ideal Doppler model in emission-time kinematics: `speed_of_sound`, observed frequency, ideal curve from trajectory. |
| `tracks.py` | Extract a Doppler event from a spectrogram window and fit the ideal model (CPA time, rest fundamental, speed, slant distance, score, burst share). |
| `search.py` | Generate candidate observer points from flight-pair geometry, apply CPA gates, silence filter and scoring. |
| `score.py` | Score a candidate observer by modelling the exact Doppler curve it would hear; extract ridge and brightness modes. |
| `verdict.py` | Decide whether the winning candidate is distinguishable from the null distribution of wrong pairs, using the exponential-tail argument. |
| `geo.py` | ECEF/ENU conversions for lat/lon/alt (lla_to_enu broadcasts). |
| `terrain.py` | AWS Terrain Tiles (Terrarium encoding) for ground elevation, cached on disk. |
| `metadata.py` | Extract the recording's creation time (via `ffprobe` tags). Metadata is unreliable, so callers always confirm the start time. |
| `adsb.py` | Parse adsb.lol `globe_history` daily archive traces, filter to a bounding box, load ICAO Doc 8643 aircraft types. |
| `fetch.py` | Download the (possibly split) daily archive tar from the adsb.lol GitHub releases. |
| `pipeline.py` | Orchestration: cache management, day-index building, candidate table caching. |

## Geometry and scoring in brief

Two Doppler events heard `dt` apart at slant distances `d1` and `d2` mean the two aircraft were within `d1 + d2` of each other at emission times `dt` apart. The join is a cheap geometric join over the day's trajectories; each surviving pair yields a lens (ground points where both could be heard), and each lens point is scored by modelling the Doppler curve that point would produce.

A candidate location is judged against the null distribution of wrong pairs: the best wrong-pair scores are taken to have an exponential tail, and the winner's margin above that tail decides the verdict.
