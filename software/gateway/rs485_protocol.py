"""RS485 Master-Slave ASCII Framing & XOR Checksum Protocol for Cat6 Bus."""

from dataclasses import dataclass, field
import json
import math
from typing import Optional


_METRICS = frozenset({
    "motion_score", "best_state", "comm_state", "rssi", "snr_db", "prr", "pkt_s", "pkt_c"
})


@dataclass
class RxTelemetry:
    """Processed Sensing + Communication telemetry emitted by an ESP32 Rx node."""

    rx_id: int
    mode: str
    occupied: bool
    motion_score: float
    best_state: int
    comm_state: int
    rssi: int
    snr_db: float
    prr: float
    sensing_pkts: Optional[int] = 0
    comm_pkts: int = 0
    # Legacy fusion uses numeric defaults. Displays can distinguish missing values from zero.
    absent_metrics: frozenset[str] = field(default=frozenset(), compare=False)


def compute_xor_checksum(payload: str) -> str:
    """Compute 2-hex-digit 8-bit XOR checksum matching ESP32 rs485_bus.c."""
    cs = 0
    for byte in payload.encode("ascii", errors="ignore"):
        cs ^= byte
    return f"{cs:02X}"


def build_poll_frame(rx_id: int) -> bytes:
    """Build RS485 Master poll frame '@POLL,<rx_id>*<CS>\\n'."""
    payload = f"POLL,{rx_id}"
    cs = compute_xor_checksum(payload)
    return f"@{payload}*{cs}\n".encode("ascii")


def _integer(value, lower: int, upper: int) -> int:
    if isinstance(value, bool) or (isinstance(value, float) and not value.is_integer()):
        raise ValueError("Expected an integer")
    number = int(value)
    if not lower <= number <= upper:
        raise ValueError("Telemetry integer out of range")
    return number


def _metric(value, lower: float, upper: float = math.inf) -> float:
    number = float(value)
    if isinstance(value, bool) or not math.isfinite(number) or not lower <= number <= upper:
        raise ValueError("Invalid telemetry metric")
    return number


def parse_data_frame(raw_line: str) -> Optional[RxTelemetry]:
    """Validate checksum and parse '$DATA,<JSON>*<CS>' from RS485 Cat6 bus."""
    line = raw_line.strip()
    if not line.isascii() or not line.startswith("$DATA,") or "*" not in line:
        return None

    body_without_prefix = line[1:]  # Strip leading '$'
    try:
        payload, cs_hex = body_without_prefix.rsplit("*", 1)
    except ValueError:
        return None

    if len(cs_hex) != 2 or compute_xor_checksum(payload).upper() != cs_hex.upper():
        return None

    json_str = payload[len("DATA,") :]
    try:
        data = json.loads(json_str)
        if not isinstance(data, dict):
            return None
        occupied = data["occupied"]
        if occupied not in (0, 1, "0", "1"):
            return None
        mode = data.get("mode", "dual")
        if not isinstance(mode, str) or not mode.strip():
            return None
        return RxTelemetry(
            rx_id=_integer(data["rx_id"], 1, 255),
            mode=mode,
            occupied=occupied in (1, "1"),
            motion_score=_metric(data.get("motion_score", 0.0), 0),
            best_state=_integer(data.get("best_state", 0), 0, 255),
            comm_state=_integer(data.get("comm_state", 0), 0, 255),
            rssi=_integer(data.get("rssi", -90), -128, 0),
            snr_db=_metric(data.get("snr_db", 0.0), -128, 128),
            prr=_metric(data.get("prr", 0.0), 0, 1),
            sensing_pkts=_integer(data["pkt_s"], 0, 0xFFFFFFFF) if "pkt_s" in data else None,
            comm_pkts=_integer(data.get("pkt_c", 0), 0, 0xFFFFFFFF),
            absent_metrics=_METRICS.difference(data),
        )
    except (ValueError, KeyError, TypeError, OverflowError, RecursionError):
        return None
