"""Engine configuration.

Deliberately a plain dataclass: no pydantic, no config files yet. Env vars exist
so the eventual Flask process can pass capture settings straight through.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

ENV_IFACE = "ENGINE_IFACE"
ENV_BPF = "ENGINE_BPF"
ENV_PCAP = "ENGINE_PCAP"


@dataclass(slots=True)
class CaptureConfig:
    pcap_path: Path | None = None
    iface: str | None = None
    bpf: str | None = None  # P1 placeholder: BPF filtering is not implemented
    snaplen: int = 65535  # validated, but not enforced by the P0 file reader
    promiscuous: bool = True  # P1 placeholder: live capture only
    read_timeout_ms: int = 100  # P1 placeholder: live capture only
    buffer_size: int = 8 * 1024 * 1024  # P1 placeholder: live capture only
    queue_max: int = 8192
    limit: int | None = None  # stop after N packets (tests, demos)

    @classmethod
    def from_env(cls, **overrides: object) -> "CaptureConfig":
        cfg = cls(
            pcap_path=Path(os.environ[ENV_PCAP]) if os.environ.get(ENV_PCAP) else None,
            iface=os.environ.get(ENV_IFACE) or None,
            bpf=os.environ.get(ENV_BPF) or None,
        )
        for key, value in overrides.items():
            if value is not None:
                setattr(cfg, key, value)
        return cfg

    @property
    def source(self) -> str:
        if self.pcap_path is not None:
            return str(self.pcap_path)
        return self.iface or "<none>"

    def validate(self) -> None:
        if self.pcap_path is None and self.iface is None:
            raise ValueError("no capture source: pass pcap_path or iface")
        if self.snaplen <= 0:
            raise ValueError("snaplen must be positive")
        if self.queue_max <= 0:
            raise ValueError("queue_max must be positive")
