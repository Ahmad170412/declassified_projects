"""Capture sources.

P0 ships exactly one: a plain pcap file reader, so the entire decode/parse layer
is testable with no privileges, no BPF device and no network. The live libpcap
backend lands in P1 behind the same :class:`CapturedPacket` iterator.
"""

from __future__ import annotations

import struct
from dataclasses import dataclass
from pathlib import Path
from typing import BinaryIO, Iterator

MAGIC_MICROSECOND = 0xA1B2C3D4
MAGIC_NANOSECOND = 0xA1B23C4D
MAGIC_PCAPNG = 0x0A0D0D0A
MAGIC_PCAP_MODIFIED = 0xA1B2CD34

LINKTYPE_ETHERNET = 1

_RECORD_HEADER = 16
_GLOBAL_HEADER = 24
_MAX_REASONABLE_CAPLEN = 262_144


class CaptureError(RuntimeError):
    """A capture source could not be opened or read."""


@dataclass(frozen=True, slots=True)
class CapturedPacket:
    ts: float
    caplen: int
    original_len: int
    data: bytes
    index: int


class PcapFileReader:
    """Iterate the packets in a classic (libpcap) capture file.

    Both byte orders and both timestamp resolutions are supported. pcapng is not
    yet, and says so instead of returning nonsense.
    """

    def __init__(self, path: Path | str) -> None:
        self.path = Path(path)
        self.linktype: int = LINKTYPE_ETHERNET
        self._fh: BinaryIO | None = None
        self._endian = "<"
        self._divisor = 1_000_000.0
        self._index = 0
        self._open()

    def _open(self) -> None:
        try:
            self._fh = self.path.open("rb")
        except OSError as exc:
            reason = exc.strerror or str(exc)
            raise CaptureError(f"cannot open capture file {self.path}: {reason}") from exc

        header = self._fh.read(_GLOBAL_HEADER)
        if len(header) < _GLOBAL_HEADER:
            self._fh.close()
            raise CaptureError(f"{self.path} is too short to be a pcap file")

        magic = struct.unpack("<I", header[:4])[0]
        if magic == MAGIC_PCAPNG or struct.unpack(">I", header[:4])[0] == MAGIC_PCAPNG:
            self._fh.close()
            raise CaptureError(
                f"{self.path} is pcapng, which is not supported yet; "
                f"write a classic pcap instead (tcpdump -w out.pcap)"
            )
        be = struct.unpack(">I", header[:4])[0]
        if magic in (MAGIC_MICROSECOND, MAGIC_NANOSECOND):
            self._endian = "<"
        elif be in (MAGIC_MICROSECOND, MAGIC_NANOSECOND):
            self._endian = ">"
            magic = be
        elif magic == MAGIC_PCAP_MODIFIED or be == MAGIC_PCAP_MODIFIED:
            self._fh.close()
            raise CaptureError(f"{self.path} uses the modified pcap format; unsupported")
        else:
            self._fh.close()
            raise CaptureError(f"{self.path} is not a pcap file")

        self._divisor = 1_000_000_000.0 if magic == MAGIC_NANOSECOND else 1_000_000.0
        self.linktype = struct.unpack(f"{self._endian}I", header[20:24])[0]
        if self.linktype != LINKTYPE_ETHERNET:
            self._fh.close()
            raise CaptureError(
                f"{self.path} has link type {self.linktype}; only Ethernet "
                f"({LINKTYPE_ETHERNET}) is supported"
            )

    def __iter__(self) -> Iterator[CapturedPacket]:
        if self._fh is None:
            raise CaptureError("capture file is closed")
        record = struct.Struct(f"{self._endian}IIII")
        fh = self._fh
        while True:
            raw = fh.read(_RECORD_HEADER)
            if not raw:
                return
            if len(raw) < _RECORD_HEADER:
                raise CaptureError(f"{self.path} ends mid record header (truncated)")
            ts_sec, ts_frac, caplen, original_len = record.unpack(raw)
            if caplen > _MAX_REASONABLE_CAPLEN:
                raise CaptureError(
                    f"{self.path} has an implausible record length {caplen} at packet "
                    f"{self._index}; file is corrupt"
                )
            data = fh.read(caplen)
            if len(data) < caplen:
                raise CaptureError(
                    f"{self.path} ends mid packet {self._index} (truncated)"
                )
            yield CapturedPacket(
                ts=ts_sec + ts_frac / self._divisor,
                caplen=caplen,
                original_len=original_len,
                data=data,
                index=self._index,
            )
            self._index += 1

    def close(self) -> None:
        if self._fh is not None:
            self._fh.close()
            self._fh = None

    def __enter__(self) -> "PcapFileReader":
        return self

    def __exit__(self, *exc_info: object) -> None:
        self.close()
