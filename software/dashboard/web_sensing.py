"""Experimental motion detection for the web bench, with one detector per Rx.

Use monotonic seconds for all timestamps. Only a new CSI sample can advance
the 2.5 s persistence timer. Browser polling, RSSI and repeated WAIT messages
are not measurements. MCU status packets already contain the board's decision.
"""

from collections import deque
import math

import numpy as np

from software.dashboard.csi_protocol import Sample
from software.gateway.rs485_protocol import RxTelemetry


BASELINE_SIZE = 30
WINDOW_SIZE = 5
STALE_SECONDS = 3.0
HISTORY_SECONDS = 30.0

# LLTF buffer order: 0..31, -32..-1. Use only the active bins common to
# complete frames and frames whose first two complex values were invalid.
ACTIVE_BINS = np.r_[2:27, 38:64]


class Detector:
    def __init__(self, threshold: float = 0.35, persistence_seconds: float = 2.5):
        self.persistence_seconds = persistence_seconds
        self.reset()
        self.set_threshold(threshold)

    def reset(self) -> None:
        """Forget the previous calibration when the receiver or target changes."""
        self._calibrating = False
        self._baseline = None
        self._calibration = []
        self._last = None
        self._deviations = deque(maxlen=WINDOW_SIZE)
        self._history = deque(maxlen=512)
        self._above_since = None
        self._occupied = None

    def calibrate(self) -> None:
        self.reset()
        self._calibrating = True

    def set_threshold(self, value: float) -> None:
        if isinstance(value, bool) or not isinstance(value, (float, int)) or not 0.01 <= value <= 2.0:
            raise ValueError("Ngưỡng chuyển động phải nằm trong khoảng 0,01 đến 2,00.")
        self.threshold = float(value)
        self._above_since = None
        self._occupied = None
        self._deviations.clear()

    def feed(self, sample: Sample, now: float) -> None:
        if sample.first_bin not in (0, 2) or len(sample.amplitudes) + sample.first_bin != 64:
            return
        amplitudes = sample.amplitudes[ACTIVE_BINS - sample.first_bin]
        if not np.isfinite(amplitudes).all() or not np.any(amplitudes > 0):
            return
        if self._last is not None and now - self._last >= STALE_SECONDS:
            self._calibration.clear()
            self._deviations.clear()
            self._above_since = None
            self._occupied = None
        self._last = now
        if self._calibrating:
            self._calibration.append(amplitudes)
            if len(self._calibration) == BASELINE_SIZE:
                self._baseline = np.median(self._calibration, axis=0)
                self._calibration.clear()
                self._calibrating = False
            return
        if self._baseline is None:
            return

        # Mean absolute relative change from the empty-room amplitude per bin.
        # The unit floor matches the firmware's treatment of near-zero bins.
        delta = np.abs(amplitudes - self._baseline) / np.maximum(self._baseline, 1.0)
        self._deviations.append((now, float(delta.mean())))
        if len(self._deviations) < WINDOW_SIZE or now - self._deviations[0][0] >= STALE_SECONDS:
            self._above_since = None
            self._occupied = None
            return

        score = float(np.median([change for _, change in self._deviations]))
        self._history.append((now, score))
        if score < self.threshold:
            self._above_since = None
        elif self._above_since is None:
            self._above_since = now
        self._occupied = self._above_since is not None and now - self._above_since >= self.persistence_seconds

    def snapshot(self, now: float) -> dict:
        age = None if self._last is None else max(now - self._last, 0.0)
        if self._baseline is None and not self._calibrating:
            state = "uncalibrated"
        elif age is not None and age >= STALE_SECONDS:
            state = "stale"
        elif self._calibrating:
            state = "calibrating"
        elif self._occupied is None:
            state = "waiting"
        else:
            state = "ready"
        return {
            "state": state,
            "threshold": self.threshold,
            "calibrated": self._baseline is not None,
            "progress": BASELINE_SIZE if self._baseline is not None else len(self._calibration),
            "required": BASELINE_SIZE,
            "age_s": age,
            "score": self._history[-1][1] if state == "ready" else None,
            "occupied": self._occupied if state == "ready" else None,
            "history": [
                [round(now - timestamp, 3), round(score, 5)]
                for timestamp, score in self._history if now - timestamp <= HISTORY_SECONDS
            ],
        }


def compact_status(packet: RxTelemetry | None, received: float | None, now: float) -> dict:
    """Display the decision made on the board independently of the PC threshold."""
    age = None if received is None else max(now - received, 0.0)
    status = {
        "state": "waiting", "age_s": age, "occupied": None, "score": None,
        "rssi": None, "snr_db": None, "prr": None,
    }
    if packet is None or age is None:
        return status
    if age >= STALE_SECONDS:
        status["state"] = "stale"
        return status
    missing = packet.absent_metrics
    if "rssi" not in missing and (packet.sensing_pkts != 0 or packet.comm_pkts):
        status["rssi"] = packet.rssi
    if packet.comm_pkts or "pkt_c" in missing:
        if "snr_db" not in missing and math.isfinite(packet.snr_db):
            status["snr_db"] = packet.snr_db
        if "prr" not in missing and 0 <= packet.prr <= 1:
            status["prr"] = packet.prr
    # A status-only packet may omit counts. An explicit zero signals no CSI.
    if packet.sensing_pkts != 0:
        status.update(state="ready", occupied=packet.occupied)
        if "motion_score" not in missing and math.isfinite(packet.motion_score):
            status["score"] = packet.motion_score
    return status


def aggregate(nodes: dict[int, dict]) -> dict:
    """OR across the requested receivers with an explicit unknown result for gaps."""
    ready = {key: node for key, node in nodes.items() if node["state"] == "ready"}
    active = sorted(key for key, node in ready.items() if node["occupied"])
    scored = {key: ready[key]["score"] for key in active or ready if ready[key]["score"] is not None}
    strongest = max(scored, key=scored.get, default=None)
    occupied = None
    if active:
        occupied = True
    elif ready and len(ready) == len(nodes):
        occupied = False
    return {
        "occupied": occupied,
        "ready": len(ready),
        "active": active,
        "strongest": strongest,
        "score": ready[strongest]["score"] if strongest is not None else None,
    }
