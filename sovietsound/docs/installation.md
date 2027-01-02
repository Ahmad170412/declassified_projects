# Installation

## Requirements

- **Python 3.12+**
- **ffmpeg** and **ffprobe** on `PATH` (needed for decoding and metadata)
- Internet access (adsb.lol GitHub release assets, AWS Terrain Tiles, OpenSky metadata)

## Set up a virtual environment

Recommended with `uv`:

```bash
uv sync
```

Or with plain `pip`:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e .
```

`main.py` auto-detects a `.venv` directory next to itself and re-executes inside it, so plain `python3 main.py` works from anywhere.

## Verify the install

```bash
python3 -m pytest
```

All tests run offline against a synthetic WAV file. A passing suite confirms the numerics (Doppler physics, whitening, fitting, geolocation) are intact.

## Manual dependency list

If you do not want `uv`, install the direct dependencies:

```bash
pip install numpy scipy pandas rich requests
```

`pandas` is only used for the candidate table during search, and `scipy` for the spectrogram and the least-squares fit.
