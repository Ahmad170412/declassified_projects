"""Project Justice — capture engine.

Headless and dependency-free: it takes packets in, and emits frozen event
objects. It knows nothing about AI services (that is ``/filter``) and nothing
about people or device names (that is ``/mapping``).

    python -m engine --pcap capture.pcap
"""

from __future__ import annotations

from .capture import CapturedPacket, CaptureError, PcapFileReader
from .config import CaptureConfig
from .pipeline import Engine
from .types import HealthSnapshot, PacketEvent

__all__ = [
    "CaptureConfig",
    "CaptureError",
    "CapturedPacket",
    "Engine",
    "HealthSnapshot",
    "PacketEvent",
    "PcapFileReader",
    "__version__",
]

__version__ = "0.1.0"
