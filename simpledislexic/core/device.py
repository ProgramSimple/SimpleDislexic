"""Device capability detection used to recommend a performance tier."""
from __future__ import annotations

import os
from dataclasses import dataclass

try:
    import psutil
except ImportError:  # pragma: no cover - psutil is a declared dependency
    psutil = None


@dataclass(frozen=True)
class DeviceInfo:
    ram_gb: float
    cores: int

    @property
    def recommended_tier(self) -> str:
        return recommend_tier(self.ram_gb, self.cores)


def recommend_tier(ram_gb: float, cores: int) -> str:
    """Low: <6 GB RAM or <=2 cores. High: >=16 GB and >=8 cores. Otherwise mid.

    The local AI model needs roughly 1-2 GB of free RAM, so anything below
    ~6 GB total is treated as low end.
    """
    if ram_gb < 6 or cores <= 2:
        return "low"
    if ram_gb >= 16 and cores >= 8:
        return "high"
    return "mid"


def detect() -> DeviceInfo:
    cores = os.cpu_count() or 1
    ram_gb = 4.0
    if psutil is not None:
        try:
            ram_gb = psutil.virtual_memory().total / 1024**3
        except Exception:  # noqa: BLE001 - be robust on odd platforms
            pass
    return DeviceInfo(ram_gb=round(ram_gb, 1), cores=cores)
