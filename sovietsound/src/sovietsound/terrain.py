"""Ground elevation from AWS Terrain Tiles (Terrarium encoding), cached on disk.

Search assumes a flat sea-level observer without this; a few hundred metres of terrain
shifts every slant distance, so a DEM sharpens both the gates and the ranking.
"""
from __future__ import annotations

import os
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import requests

from .pipeline import cache_dir

_URL = "https://s3.amazonaws.com/elevation-tiles-prod/terrarium/{z}/{x}/{y}.png"


class TerrainUnavailable(RuntimeError):
    """Raised when a tile cannot be fetched and elevation is required."""


class Terrain:
    """Terrarium DEM tiles: elevation (m) = R*256 + G + B/256 - 32768."""

    def __init__(self, zoom: int = 12, cache: str | Path | None = None):
        self.z = zoom
        self.cache = Path(cache) if cache else cache_dir() / "terrarium" / str(zoom)
        self.cache.mkdir(parents=True, exist_ok=True)
        self._mem: dict[tuple[int, int], np.ndarray] = {}

    def _path(self, x: int, y: int) -> Path:
        return self.cache / f"{x}_{y}.png"

    def _download(self, x: int, y: int) -> None:
        p = self._path(x, y)
        if p.exists():
            return
        last = None
        for attempt in range(4):
            try:
                r = requests.get(_URL.format(z=self.z, x=x, y=y), timeout=60)
                r.raise_for_status()
                # write-then-rename: a concurrent worker never sees a partial tile
                tmp = p.with_name(f"{p.name}.{os.getpid()}.part")
                tmp.write_bytes(r.content)
                os.replace(tmp, p)
                return
            except requests.RequestException as exc:
                last = exc
        raise TerrainUnavailable(f"could not fetch terrain tile {self.z}/{x}/{y}: {last}")

    def prefetch(self, tiles, workers: int = 16) -> None:
        missing = [t for t in tiles if not self._path(*t).exists()]
        if missing:
            with ThreadPoolExecutor(max_workers=workers) as ex:
                list(ex.map(lambda t: self._download(*t), missing))

    def _tile(self, x: int, y: int) -> np.ndarray:
        k = (x, y)
        if k in self._mem:
            return self._mem[k]
        self._download(x, y)
        img = _read_png_rgb(self._path(x, y))
        elev = img[..., 0] * 256.0 + img[..., 1] + img[..., 2] / 256.0 - 32768.0
        self._mem[k] = elev
        return elev

    def elevation(self, lat, lon) -> np.ndarray:
        """Elevation in metres (MSL) for arrays of lat/lon. Nearest pixel."""
        lat = np.atleast_1d(np.asarray(lat, float))
        lon = np.atleast_1d(np.asarray(lon, float))
        n = 2 ** self.z
        xf = (lon + 180.0) / 360.0 * n
        latr = np.radians(np.clip(lat, -89.99, 89.99))
        yf = (1.0 - np.log(np.tan(latr) + 1.0 / np.cos(latr)) / np.pi) / 2.0 * n
        xt = np.floor(xf).astype(int)
        yt = np.floor(yf).astype(int)
        px = np.clip(((xf - xt) * 256).astype(int), 0, 255)
        py = np.clip(((yf - yt) * 256).astype(int), 0, 255)
        out = np.zeros(lat.shape)
        tiles = set(zip(xt.tolist(), yt.tolist()))
        self.prefetch(tiles)
        for (tx, ty) in tiles:
            m = (xt == tx) & (yt == ty)
            out[m] = self._tile(tx, ty)[py[m], px[m]]
        return out


def _read_png_rgb(path: Path) -> np.ndarray:
    """Minimal 8-bit RGB/grey PNG decoder (no Pillow dependency)."""
    import struct
    import zlib

    data = Path(path).read_bytes()
    if data[:8] != b"\x89PNG\r\n\x1a\n":
        raise TerrainUnavailable(f"{path} is not a PNG")
    pos = 8
    idat = []
    width = height = bitdepth = color = None
    while pos + 8 <= len(data):
        (length,) = struct.unpack(">I", data[pos:pos + 4])
        ctype = data[pos + 4:pos + 8]
        chunk = data[pos + 8:pos + 8 + length]
        pos += 12 + length
        if ctype == b"IHDR":
            width, height, bitdepth, color = struct.unpack(">IIBB", chunk[:10])
        elif ctype == b"IDAT":
            idat.append(chunk)
        elif ctype == b"IEND":
            break
    if width is None or bitdepth != 8 or color not in (2, 6, 0):
        raise TerrainUnavailable(f"unsupported PNG {path} (bit depth {bitdepth}, colour {color})")
    nch = {2: 3, 6: 4, 0: 1}[color]
    raw = zlib.decompress(b"".join(idat))
    stride = width * nch
    out = np.empty((height, stride), np.uint8)
    prev = np.zeros(stride, np.int32)
    p = 0
    for y in range(height):
        ftype = raw[p]
        p += 1
        line = np.frombuffer(raw[p:p + stride], np.uint8).astype(np.int32)
        p += stride
        if ftype == 0:
            cur = line
        elif ftype == 1:                       # Sub
            cur = line.copy()
            for i in range(nch, stride):
                cur[i] = (cur[i] + cur[i - nch]) & 0xFF
        elif ftype == 2:                       # Up
            cur = (line + prev) & 0xFF
        elif ftype == 3:                       # Average
            cur = line.copy()
            for i in range(stride):
                left = cur[i - nch] if i >= nch else 0
                cur[i] = (cur[i] + ((left + prev[i]) >> 1)) & 0xFF
        elif ftype == 4:                       # Paeth
            cur = line.copy()
            for i in range(stride):
                a = cur[i - nch] if i >= nch else 0
                b = prev[i]
                c = prev[i - nch] if i >= nch else 0
                pa, pb, pc = abs(b - c), abs(a - c), abs(a + b - 2 * c)
                pr = a if (pa <= pb and pa <= pc) else (b if pb <= pc else c)
                cur[i] = (cur[i] + pr) & 0xFF
        else:
            raise TerrainUnavailable(f"bad PNG filter {ftype} in {path}")
        out[y] = cur.astype(np.uint8)
        prev = cur
    if nch == 1:
        return np.repeat(out.reshape(height, width, 1), 3, axis=2)
    return out.reshape(height, width, nch)[:, :, :3]