"""Stream an adsb.lol day archive straight from GitHub, keeping only the traces that touch a
bounding box. Nothing is written to disk but the result, so a 4 GB day costs no local space."""
from __future__ import annotations

import warnings
import io

warnings.filterwarnings("ignore", message=".*doesn't match a supported version.*")
import re
import tarfile
import time
from typing import Callable, Iterable, Iterator

import requests

from .adsb import TRACE_PARSE_ERRORS, Trace, in_bbox, parse_trace_bytes

TRACE_RE = re.compile(r"trace_full_([0-9a-f~]+)\.json$")
API = "https://api.github.com/repos/adsblol/globe_history_{year}/releases/tags/{tag}"


class FetchError(RuntimeError):
    """A friendly error for the CLI: no archive, bad date, network failure, etc."""


def release_asset_urls(date: str, pod: str = "planes-readsb-prod-0") -> list[str]:
    """Download URLs of the (possibly split) tar for one UTC day, date = 'YYYY-MM-DD'."""
    try:
        y, m, d = date.split("-")
    except ValueError:
        raise FetchError(f"date must be YYYY-MM-DD, got {date!r}") from None
    tag = f"v{y}.{m}.{d}-{pod}"
    try:
        r = requests.get(API.format(year=y, tag=tag), timeout=60)
    except requests.RequestException as exc:
        raise FetchError(f"could not reach GitHub for {date}: {exc}") from exc
    if r.status_code == 404:
        raise FetchError(
            f"no adsb.lol archive for {date} (tag {tag}). Check the date is in the past "
            "and has data; try a nearby day or the staging pod."
        )
    try:
        r.raise_for_status()
    except requests.HTTPError as exc:
        raise FetchError(f"GitHub returned {r.status_code} for the {date} archive") from exc
    assets = sorted((a for a in r.json().get("assets", []) if ".tar" in a["name"]), key=lambda a: a["name"])
    if not assets:
        raise FetchError(f"the {date} release has no .tar assets")
    return [a["browser_download_url"] for a in assets]


class _ChainedHTTP(io.RawIOBase):
    """A read-only stream over several URLs in sequence, resuming with Range on dropped connections."""

    def __init__(self, urls: list[str], retries: int = 20, chunk: int = 1 << 20):
        self.urls, self.retries, self.chunk = urls, retries, chunk
        self.i, self.pos, self.resp, self.buf = 0, 0, None, b""
        self.total = 0

    def readable(self):
        return True

    def _open(self):
        for k in range(self.retries):
            try:
                h = {"Range": f"bytes={self.pos}-"} if self.pos else {}
                r = requests.get(self.urls[self.i], headers=h, stream=True, timeout=120)
                if r.status_code in (200, 206):
                    if self.pos and r.status_code == 200:
                        raise IOError("server ignored Range; cannot resume")
                    self.resp = r.iter_content(self.chunk)
                    return
                r.close()
            except (requests.RequestException, IOError) as e:
                if k == self.retries - 1:
                    raise
            time.sleep(min(60, 2 ** k))

    def readinto(self, b):
        while not self.buf:
            if self.i >= len(self.urls):
                return 0
            if self.resp is None:
                self._open()
            try:
                self.buf = next(self.resp)
                self.pos += len(self.buf); self.total += len(self.buf)
            except StopIteration:
                self.i += 1; self.pos = 0; self.resp = None
            except requests.RequestException:
                self.resp = None          # reopen with Range at self.pos
        n = min(len(b), len(self.buf))
        b[:n] = self.buf[:n]; self.buf = self.buf[n:]
        return n


def _parse_quiet(raw: bytes, icao: str) -> Trace | None:
    """parse_trace_bytes that treats corrupt/unreadable documents as missing (None)."""
    try:
        return parse_trace_bytes(raw, icao)
    except TRACE_PARSE_ERRORS:
        return None


def iter_tar_traces(fileobj, bbox, alt_max: float | None = None,
                    t_range: tuple[float, float] | None = None,
                    progress: Callable[[int, int], None] | None = None) -> Iterator[Trace]:
    """Yield traces touching bbox (and alt/time filters) from a tar stream."""
    n_seen = 0
    with tarfile.open(fileobj=fileobj, mode="r|") as tf:
        for m in tf:
            if not m.isfile():
                continue
            mm = TRACE_RE.search(m.name)
            if not mm:
                continue
            n_seen += 1
            raw = tf.extractfile(m).read()
            tr = _parse_quiet(raw, mm.group(1))
            if tr is None or not in_bbox(tr, bbox):
                if progress and n_seen % 2000 == 0:
                    progress(n_seen, getattr(fileobj, "total", 0))
                continue
            if alt_max is not None and not (tr.alt <= alt_max).any():
                if progress and n_seen % 2000 == 0:
                    progress(n_seen, getattr(fileobj, "total", 0))
                continue
            if t_range is not None:
                lo, hi = t_range
                if not ((tr.t >= lo) & (tr.t <= hi)).any():
                    if progress and n_seen % 2000 == 0:
                        progress(n_seen, getattr(fileobj, "total", 0))
                    continue
            yield tr
            if progress and n_seen % 2000 == 0:
                progress(n_seen, getattr(fileobj, "total", 0))


def fetch_day(date: str, bbox, pod: str = "planes-readsb-prod-0",
              alt_max: float | None = None,
              t_range: tuple[float, float] | None = None,
              progress: Callable[[int, int], None] | None = None) -> list[Trace]:
    urls = release_asset_urls(date, pod)
    stream = _ChainedHTTP(urls)
    prog = (lambda n, _: progress(n, stream.total)) if progress else None
    return list(iter_tar_traces(io.BufferedReader(stream, 1 << 22), bbox, alt_max=alt_max,
                                t_range=t_range, progress=prog))
