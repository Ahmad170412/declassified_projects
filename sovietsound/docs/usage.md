# Usage

## Interactive CLI

```bash
python3 main.py
```

The CLI runs a two-phase workflow.

### Phase 1 — Process a recording

1. Enter the path to a recording (WAV, MP3, OGG — anything `ffmpeg` can decode).
2. The tool builds a whitened spectrogram of the 40-450 Hz band and scans for Doppler events.
3. Each detected flyover prints its raw fit: closest-approach time, rest fundamental, ground speed, slant distance, fit score, burst contamination.

If nothing is detected, the recording has no usable blade-pass tone (or is too quiet / too short).

### Phase 2 — Geolocate

1. Confirm the UTC start time that the tool extracted from the file's metadata (re-encoding strips this, so it always asks).
2. Choose a search region:
   - `lat lon radius_km` — a circle around a point.
   - A place name — resolved via Open-Elevation/OSM.
   - `conus` or `world` — the full adsb.lol dataset for the date.
3. Optionally set an altitude cap and a time window.

The tool then:

- Streams the adsb.lol daily archive for the recording's date, keeping only propeller aircraft that pass through the region.
- Joins flight pairs whose separation is consistent with the two events.
- Lays ground points in the resulting "lenses" and scores each candidate location against the audio using exact closest-approach geometry and an exponential-tail verdict statistic.
- Prints a ranked table of the best candidate locations, with a confidence verdict (`PROBABLY`/`MAYBE`/`UNRESOLVED`/`NO FIT`).

You can refine the winner on a finer grid, repeat the search with different parameters, or exit.

## Caching

Everything narrow (date, bounding box, time window, altitude cap) is cached under `~/.cache/sovietsound` (override with `SOVIETSOUND_CACHE`). A repeated geolocate with the same region reuses the day index; changing any parameter creates a new cached index.

## Environment variables

| Variable | Purpose |
| --- | --- |
| `SOVIETSOUND_CACHE` | Directory for cached day indexes and candidate tables |
| `DOPPLERTRACK_CACHE` | Directory for the Doc 8643 aircraft type metadata cache |

## Tests

```bash
python3 -m pytest
```

The suite is fully offline; it uses a synthetic WAV and stubbed network calls.
