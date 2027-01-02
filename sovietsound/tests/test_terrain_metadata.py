"""Terrain (DEM) decoding and the metadata helpers that don't need network."""
import struct
import zlib

import numpy as np
import pytest

from sovietsound.metadata import _parse_bext, _parse_timestamp
from sovietsound.terrain import TerrainUnavailable, _read_png_rgb


def _png(width, height, rgb_rows, color=2):
    """Minimal PNG writer for tests (no filtering)."""
    nch = 3 if color == 2 else 4
    raw = b"".join(b"\x00" + bytes(row) for row in rgb_rows)

    def chunk(tag, payload):
        return (struct.pack(">I", len(payload)) + tag + payload
                + struct.pack(">I", zlib.crc32(tag + payload) & 0xFFFFFFFF))

    ihdr = struct.pack(">IIBBBBB", width, height, 8, color, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr)
            + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b""))


def test_read_png_rgb_round_trip(tmp_path):
    rows = [[10, 20, 30, 40, 50, 60], [70, 80, 90, 100, 110, 120]]
    p = tmp_path / "t.png"
    p.write_bytes(_png(2, 2, rows))
    arr = _read_png_rgb(p)
    assert arr.shape == (2, 2, 3)
    assert arr[0, 0].tolist() == [10, 20, 30]
    assert arr[1, 1].tolist() == [100, 110, 120]


def test_read_png_rejects_non_png(tmp_path):
    p = tmp_path / "t.png"
    p.write_bytes(b"not a png")
    with pytest.raises(TerrainUnavailable):
        _read_png_rgb(p)


def test_parse_bext_reads_date_and_time():
    body = bytearray(602)
    body[320:330] = b"2024:12:28"
    body[330:338] = b"09:15:00"
    dt = _parse_bext(bytes(body))
    assert dt is not None
    assert (dt.year, dt.month, dt.day, dt.hour, dt.minute) == (2024, 12, 28, 9, 15)


def test_parse_bext_missing_fields_is_none():
    assert _parse_bext(bytes(602)) is None


@pytest.mark.parametrize("raw,ok", [
    ("2024-12-28T09:15:00Z", (2024, 12, 28, 9, 15, 0)),
    ("2024-12-28 09:15:00", (2024, 12, 28, 9, 15, 0)),
    ("2024-12-28T09:15:00+02:00", (2024, 12, 28, 7, 15, 0)),
    ("garbage", None),
])
def test_parse_timestamp(raw, ok):
    dt = _parse_timestamp(raw)
    if ok is None:
        assert dt is None
    else:
        assert (dt.year, dt.month, dt.day, dt.hour, dt.minute, dt.second) == ok