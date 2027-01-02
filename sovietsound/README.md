> **ARCHIVED / DECLASSIFIED (2027-01-02).** This project was abandoned due to no real use case, too costly to develop and maintain, and no ROI. It is published for reference only — unmaintained and not intended for production use. See [docs/abandonment.md](docs/abandonment.md) for the rationale.

# SovietSound

[![GitHub Release](https://img.shields.io/github/v/release/Ahmad170412/sovietsound?style=flat-square&color=blue)](https://github.com/Ahmad170412/sovietsound/releases)
[![Python Versions](https://img.shields.io/badge/python-3.12+-blueviolet?style=flat-square)](https://pypi.org/project/sovietsound/)
[![License](https://img.shields.io/github/license/Ahmad170412/sovietsound?style=flat-square&color=blue)](https://github.com/Ahmad170412/sovietsound/blob/main/LICENSE)
[![Last Commit](https://img.shields.io/github/last-commit/Ahmad170412/sovietsound?style=flat-square&color=green)](https://github.com/Ahmad170412/sovietsound/commits/main)

Acoustic geolocation from the Doppler tones of propeller aircraft.

SovietSound decodes a recording, builds a high-resolution whitened spectrogram of the
40-450 Hz band, and scans it for the Doppler sweeps that a propeller's blade-pass
tone makes as an aircraft flies over. Two detected flyovers, plus the recording's
UTC start time, are matched against historical ADS-B tracks: every candidate
location predicts a different pair of curves, and the audio picks the one that
fits.

Only propeller aircraft work -- the blade-pass tone is what carries the signal --
so jets are filtered out.

<p align="center">
   <img src="https://raw.githubusercontent.com/Ahmad170412/sovietsound/main/assets/sovietsound_demo.gif" alt="SovietSound demo" width="100%"/>
</p>

## Quick start

```bash
uv sync                      # or: pip install numpy scipy pandas rich requests
python3 main.py
```

Needs Python 3.12+, a virtual environment, and `ffmpeg` on PATH.

## Run

```bash
python3 main.py
```

Needs Python dependencies and `ffmpeg` on PATH:

```bash
uv sync                      # or: pip install numpy scipy pandas rich requests
```

## Flow

1. **Process recording** -- decode, whiten the spectrogram, detect Doppler events, print
   the raw fits (CPA time, f0, speed, slant distance, score, burst).
2. **Geolocate** -- asks for the recording's UTC start, a region (`lat lon radius_km`, a
   place name, or `conus`/`world`), an altitude cap and a time window; streams only the
   matching adsb.lol flights, joins flight pairs, scores candidate locations against the
   audio, prints a ranked table and a verdict, then optionally refines the winner on a
   fine grid.

Everything narrow (date, box, time window, altitude cap) is cached under
`~/.cache/sovietsound` (override with `SOVIETSOUND_CACHE`), so a repeat geolocate reuses the
day index instead of re-streaming the 4 GB archive.

Data: [adsb.lol](https://www.adsb.lol/docs/open-data/historical) daily archives (ODbL),
AWS Terrain Tiles for elevation, OpenSky's mirror of ICAO Doc 8643 for engine classes.

## Documentation

Full documentation is available in the `/docs` folder and built with MkDocs:

| Page | What it covers |
| --- | --- |
| [index](docs/index.md) | Overview, quick start, data sources |
| [installation](docs/installation.md) | Python/ffmpeg setup, uv/pip install, Docker notes |
| [usage](docs/usage.md) | Interactive CLI walkthrough, batch mode, caching, environment variables |
| [architecture](docs/architecture.md) | Pipeline stages, Doppler physics, scoring, terrain, verdict statistics |
| [abandonment](docs/abandonment.md) | Business rationale, technical debt, lessons learned |
| [api](docs/api.md) | Module-level docstrings for the `sovietsound` package |

## Development

```bash
python3 -m pytest
```

## License

MIT — see [LICENSE](https://github.com/Ahmad170412/sovietsound/blob/main/LICENSE).

## Support

This project is **archived and unmaintained**. No issues or PRs will be accepted.
