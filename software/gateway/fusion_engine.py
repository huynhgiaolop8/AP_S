"""Multi-Rx Fusion Engine (Sensing OR + Temporal Persistence + Communication Link Summary)."""

from dataclasses import dataclass, field
from typing import Dict, Optional

from software.gateway.rs485_protocol import RxTelemetry


@dataclass
class RoomDecision:
    """Aggregated dual-mode ISAC status across all 3 corner Rx nodes."""

    room_occupied: bool
    active_zone_rx_id: Optional[int]
    max_motion_score: float
    best_beam_state: Optional[int]
    comm_mean_snr_db: float
    comm_mean_prr: float
    rx_online_count: int
    per_rx_occupied: Dict[int, bool] = field(default_factory=dict)


class MultiRxFusionEngine:
    """Fuses independent corner Rx streams without missing single-corner occupancy."""

    def __init__(
        self,
        persistence_seconds: float = 2.5,
        empty_hold_seconds: float = 15.0,
    ) -> None:
        self.persistence_seconds = persistence_seconds
        self.empty_hold_seconds = empty_hold_seconds
        self._active_since: Dict[int, float] = {}
        self._last_confirmed_t: Optional[float] = None
        self._room_occupied: bool = False

    def update(
        self,
        rx_packets: Dict[int, RxTelemetry],
        thresholds: Dict[int, float],
        timestamp_s: float,
    ) -> RoomDecision:
        """Fuse Sensing occupancy (OR + persistence + hold) and Communication SNR/PRR."""
        confirmed_nodes: Dict[int, RxTelemetry] = {}
        per_rx_occ: Dict[int, bool] = {}

        for rx_id, pkt in rx_packets.items():
            thresh = thresholds.get(rx_id, 0.35)
            if pkt.motion_score >= thresh:
                start_t = self._active_since.setdefault(rx_id, timestamp_s)
                is_confirmed = (timestamp_s - start_t) >= self.persistence_seconds
                per_rx_occ[rx_id] = is_confirmed
                if is_confirmed:
                    confirmed_nodes[rx_id] = pkt
            else:
                self._active_since.pop(rx_id, None)
                per_rx_occ[rx_id] = False

        if confirmed_nodes:
            self._room_occupied = True
            self._last_confirmed_t = timestamp_s
            best_id = max(confirmed_nodes, key=lambda k: confirmed_nodes[k].motion_score)
            best_pkt = confirmed_nodes[best_id]
            active_zone = best_id
            best_beam = best_pkt.best_state
            max_score = best_pkt.motion_score
        else:
            # Hysteresis hold prevents flickering when a seated person pauses briefly
            if (
                self._room_occupied
                and self._last_confirmed_t is not None
                and (timestamp_s - self._last_confirmed_t) < self.empty_hold_seconds
            ):
                pass
            else:
                self._room_occupied = False

            active_zone = None
            best_beam = None
            max_score = max((p.motion_score for p in rx_packets.values()), default=0.0)

        if rx_packets:
            mean_snr = sum(p.snr_db for p in rx_packets.values()) / len(rx_packets)
            mean_prr = sum(p.prr for p in rx_packets.values()) / len(rx_packets)
        else:
            mean_snr = 0.0
            mean_prr = 0.0

        return RoomDecision(
            room_occupied=self._room_occupied,
            active_zone_rx_id=active_zone,
            max_motion_score=max_score,
            best_beam_state=best_beam,
            comm_mean_snr_db=mean_snr,
            comm_mean_prr=mean_prr,
            rx_online_count=len(rx_packets),
            per_rx_occupied=per_rx_occ,
        )
