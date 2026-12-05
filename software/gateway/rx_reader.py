"""RS485 Master Poller & Telemetry Reader over Cat6 Twisted-Pair Bus."""

import math
import time
from typing import Dict, List, Optional

import serial  # type: ignore

from software.gateway.rs485_protocol import (
    RxTelemetry,
    build_poll_frame,
    parse_data_frame,
)


class RS485MasterPoller:
    """Polls Rx1..Rx3 sequentially on a shared half-duplex RS485 COM port."""

    def __init__(
        self,
        port: str,
        baudrate: int = 115200,
        reply_timeout_ms: int = 120,
    ) -> None:
        self.port = port
        self.baudrate = baudrate
        self.timeout_s = max(0.02, reply_timeout_ms / 1000.0)
        self._ser: Optional[serial.Serial] = None

    def open(self) -> None:
        self._ser = serial.Serial(
            port=self.port,
            baudrate=self.baudrate,
            timeout=self.timeout_s,
            write_timeout=0.1,
        )

    def close(self) -> None:
        if self._ser and self._ser.is_open:
            self._ser.close()

    def poll_node(self, rx_id: int) -> Optional[RxTelemetry]:
        """Send poll command to one Rx node and validate its checksummed reply."""
        if not self._ser or not self._ser.is_open:
            raise RuntimeError("RS485 serial port is not open")

        self._ser.reset_input_buffer()
        self._ser.write(build_poll_frame(rx_id))
        self._ser.flush()

        raw = self._ser.readline().decode("ascii", errors="ignore")
        if not raw:
            return None

        telemetry = parse_data_frame(raw)
        if telemetry and telemetry.rx_id == rx_id:
            return telemetry
        return None

    def poll_all(self, rx_ids: List[int], inter_poll_delay_s: float = 0.01) -> Dict[int, RxTelemetry]:
        """Poll all configured Rx nodes once and return valid responses."""
        results: Dict[int, RxTelemetry] = {}
        for rx_id in rx_ids:
            pkt = self.poll_node(rx_id)
            if pkt is not None:
                results[rx_id] = pkt
            if inter_poll_delay_s > 0:
                time.sleep(inter_poll_delay_s)
        return results


class SimulatedRxPoller:
    """Deterministic synthetic source for testing data fusion & logging without hardware."""

    def __init__(self) -> None:
        self._start_t = time.monotonic()

    def poll_all(self, rx_ids: List[int]) -> Dict[int, RxTelemetry]:
        elapsed = time.monotonic() - self._start_t
        # Simulate someone entering Zone 1 (Rx1) between t=3s and t=12s
        person_in_zone1 = 3.0 <= (elapsed % 20.0) <= 12.0
        results: Dict[int, RxTelemetry] = {}

        for rx_id in rx_ids:
            if rx_id == 1 and person_in_zone1:
                score = 0.62 + 0.10 * math.sin(elapsed * 2.0)
                rssi, snr, prr = -58, 21.0, 0.90  # Slight attenuation due to body shadowing
            else:
                score = 0.08 + 0.02 * math.sin(elapsed + rx_id)
                rssi, snr, prr = -49, 28.5, 0.98

            results[rx_id] = RxTelemetry(
                rx_id=rx_id,
                mode="dual",
                occupied=(score >= 0.35),
                motion_score=round(score, 4),
                best_state=2 if (rx_id == 1 and person_in_zone1) else 0,
                comm_state=0,
                rssi=rssi,
                snr_db=snr,
                prr=prr,
                sensing_pkts=40,
                comm_pkts=10,
            )
        return results
