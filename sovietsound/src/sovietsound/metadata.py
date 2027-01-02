"""Extract a recording's start time from file/container metadata.

Metadata is unreliable (re-encoding, concatenation, timezone ambiguity), so
callers must present the result for confirmation before using it.
"""
from __future__ import annotations

import json
import re
import subprocess
from datetime import datetime, timezone
from pathlib import Path


def _ffprobe_creation_time(path):
    try:
        out = subprocess.run(
            ["ffprobe", "-v", "quiet", "-print_format", "json", "-show_format", str(path)],
            capture_output=True, text=True, check=True,
        ).stdout
    except (subprocess.CalledProcessError, FileNotFoundError):
        return None
    try:
        d = json.loads(out)
    except json.JSONDecodeError:
        return None
    tags = (d.get("format") or {}).get("tags") or {}
    for key in ("creation_time", "com.apple.quicktime.creationdate", "date"):
        if key in tags and tags[key]:
            return str(tags[key])
    return None


def _parse_timestamp(raw):
    s = raw.strip()
    if s.endswith("Z") or s.endswith("z"):
        s = s[:-1] + "+00:00"
    s = s.replace(" ", "T", 1)
    try:
        dt = datetime.fromisoformat(s)
    except ValueError:
        m = re.search(r"(\d{4})-(\d{2})-(\d{2})[ T](\d{2}):(\d{2}):(\d{2})", raw)
        if not m:
            return None
        y, mo, d, h, mi, se = m.groups()
        dt = datetime(int(y), int(mo), int(d), int(h), int(mi), int(se))
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _bwf_start_time(path):
    """Recording start from a WAV's Broadcast Wave (bext) chunk, if present.

    bext carries OriginatorDate ('YYYY:MM:DD'), OriginatorTime ('HH:MM:SS') and
    TimeReference (samples since midnight). Together they give the wall-clock start.
    """
    try:
        with open(path, "rb") as fh:
            header = fh.read(12)
            if len(header) < 12 or header[:4] != b"RIFF" or header[8:12] != b"WAVE":
                return None
            while True:
                hdr = fh.read(8)
                if len(hdr) < 8:
                    return None
                cid, size = hdr[:4], int.from_bytes(hdr[4:8], "little")
                if cid == b"bext":
                    body = fh.read(min(size, 602))
                    return _parse_bext(body)
                fh.seek(size + (size & 1), 1)
    except OSError:
        return None


def _parse_bext(body):
    """bext fields are fixed-offset ASCII (EBU Tech 3285)."""
    if len(body) < 348:
        return None
    date_raw = body[320:330].decode("ascii", "ignore").strip("\x00 ")
    time_raw = body[330:338].decode("ascii", "ignore").strip("\x00 ")
    if not date_raw or not time_raw:
        return None
    # bext date is 'YYYY:MM:DD' (some writers use '-' or '/')
    d = re.split(r"[-:/]", date_raw)
    t = re.split(r"[-:]", time_raw)
    if len(d) < 3 or len(t) < 3:
        return None
    try:
        dt = datetime(int(d[0]), int(d[1]), int(d[2]), int(t[0]), int(t[1]), int(t[2]))
    except ValueError:
        return None
    if len(body) >= 348:
        sample_count = int.from_bytes(body[338:346], "little")
        if sample_count:
            # TimeReference counts samples since midnight, but the sample rate is not in
            # bext; the caller passes it in when known. Without it, date+time is enough.
            pass
    return dt.replace(tzinfo=timezone.utc)


def extract_start_time(path):
    """Best-effort recording start time from container metadata, or None."""
    dt = _bwf_start_time(path)
    if dt is not None:
        return dt
    raw = _ffprobe_creation_time(path)
    if raw is None:
        return None
    return _parse_timestamp(raw)


def format_start_time(dt):
    if dt is None:
        return "(none found)"
    return dt.strftime("%Y-%m-%d %H:%M:%S UTC")