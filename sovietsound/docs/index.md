> **ARCHIVED / DECLASSIFIED (2027-01-02).** This project was abandoned due to no real use case, high development and maintenance cost, and no ROI. It is published for reference only — unmaintained and not intended for production use. See [Why it was abandoned](abandonment.md) for details.

# SovietSound

[![GitHub Release](https://img.shields.io/github/v/release/Ahmad170412/sovietsound?style=flat-square&color=blue)](https://github.com/Ahmad170412/sovietsound/releases)
[![Python Versions](https://img.shields.io/badge/python-3.12+-blueviolet?style=flat-square)](https://pypi.org/project/sovietsound/)
[![License](https://img.shields.io/github/license/Ahmad170412/sovietsound?style=flat-square&color=blue)](https://github.com/Ahmad170412/sovietsound/blob/main/LICENSE)
[![Last Commit](https://img.shields.io/github/last-commit/Ahmad170412/sovietsound?style=flat-square&color=green)](https://github.com/Ahmad170412/sovietsound/commits/main)

Acoustic geolocation from the Doppler tones of propeller aircraft.

SovietSound decodes a recording, builds a high-resolution whitened spectrogram of the 40-450 Hz band, and scans it for the Doppler sweeps that a propeller's blade-pass tone makes as an aircraft flies over. Two detected flyovers, plus the recording's UTC start time, are matched against historical ADS-B tracks: every candidate location predicts a different pair of curves, and the audio picks the one that fits.

Only propeller aircraft work — the blade-pass tone is what carries the signal — so jets are filtered out.

<p align="center">
  <img src="https://raw.githubusercontent.com/Ahmad170412/sovietsound/main/assets/sovietsound_demo.gif" alt="SovietSound demo" width="100%"/>
</p>

## Quick start

```bash
# 1. Install dependencies (requires ffmpeg on PATH)
uv sync                      # or: pip install numpy scipy pandas rich requests

# 2. Run the interactive CLI
python3 main.py
```

The tool will guide you through:
1. Selecting a WAV/MP3/OGG recording.
2. Detecting Doppler events (prints CPA time, fundamental frequency, speed, slant distance, score).
3. Entering the recording's UTC start time and a search region (lat/lon/radius, place name, or `conus`/`world`).
4. Streaming the relevant adsb.lol day archive, joining flight pairs, scoring candidate locations, and printing a ranked table with a statistical verdict.

All narrow inputs (date, bounding box, time window, altitude cap) are cached under `~/.cache/sovietsound` (override with `SOVIETSOUND_CACHE`), so repeated geolocation reuses the day index instead of re-streaming the 4 GB archive.

## Documentation

Full documentation is available in this site:

| Page | What it covers |
| --- | --- |
| [Installation](installation.md) | Python/ffmpeg setup, uv/pip install, Docker notes |
| [Usage](usage.md) | Interactive CLI walkthrough, batch mode, caching, environment variables |
| [Architecture](architecture.md) | Pipeline stages, Doppler physics, scoring, terrain, verdict statistics |
| [Why it was abandoned](abandonment.md) | Business rationale, technical debt, lessons learned |
| [API reference](api.md) | Module-level docstrings for `sovietsound` package |

## Data sources

- **ADS-B history**: [adsb.lol](https://www.adsb.lol/docs/open-data/historical) daily archives (ODbL license)
- **Elevation**: AWS Terrain Tiles (Terrarium encoding)
- **Engine classes**: OpenSky's mirror of ICAO Doc 8643 aircraft type designators

## License

MIT — see [LICENSE](https://github.com/Ahmad170412/sovietsound/blob/main/LICENSE).

## Support

This project is **archived and unmaintained**. No issues or PRs will be accepted.
