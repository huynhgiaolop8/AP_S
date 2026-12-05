"""RS485 Master-Slave ASCII Framing & XOR Checksum Protocol for Cat6 Bus."""

from dataclasses import dataclass
import json
from typing import Optional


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
    sensing_pkts: int = 0
    comm_pkts: int = 0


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


def parse_data_frame(raw_line: str) -> Optional[RxTelemetry]:
    """Validate checksum and parse '$DATA,<JSON>*<CS>' from RS485 Cat6 bus."""
    line = raw_line.strip()
    if not line.startswith("$DATA,") or "*" not in line:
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
        return RxTelemetry(
            rx_id=int(data["rx_id"]),
            mode=str(data.get("mode", "dual")),
            occupied=bool(data.get("occupied", False)),
            motion_score=float(data.get("motion_score", 0.0)),
            best_state=int(data.get("best_state", 0)),
            comm_state=int(data.get("comm_state", 0)),
            rssi=int(data.get("rssi", -90)),
            snr_db=float(data.get("snr_db", 0.0)),
            prr=float(data.get("prr", 0.0)),
            sensing_pkts=int(data.get("pkt_s", 0)),
            comm_pkts=int(data.get("pkt_c", 0)),
        )
    except (ValueError, KeyError, TypeError):
        return None
