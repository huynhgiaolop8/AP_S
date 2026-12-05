"""Serial / UART reader stub for collecting processed packets from 3 ESP32-S3 Rx nodes."""

from dataclasses import dataclass
import json
from typing import Optional


@dataclass
class RxTelemetry:
    """Compact status payload emitted by an ESP32-S3 Rx node."""

    rx_id: int
    mode: str
    occupied: bool
    motion_score: float
    best_state: int
    snr_db: Optional[float] = None


def parse_rx_line(raw_line: str) -> Optional[RxTelemetry]:
    """Parse one JSON line received over UART/USB from an ESP32-S3 Rx node."""
    try:
        data = json.loads(raw_line.strip())
        return RxTelemetry(
            rx_id=int(data["rx_id"]),
            mode=str(data.get("mode", "sensing")),
            occupied=bool(data.get("occupied", False)),
            motion_score=float(data.get("motion_score", 0.0)),
            best_state=int(data.get("best_state", 0)),
            snr_db=float(data["snr_db"]) if "snr_db" in data else None,
        )
    except (ValueError, KeyError, TypeError):
        return None
