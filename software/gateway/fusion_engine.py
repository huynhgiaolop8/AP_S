"""Multi-Rx Fusion Engine (OR with Temporal Persistence & Max-Zone localization)."""

from dataclasses import dataclass
from typing import Dict, Optional


@dataclass
class RoomDecision:
    """Aggregated room occupancy and active zone state."""

    room_occupied: bool
    active_zone_rx_id: Optional[int]
    max_motion_score: float


class MultiRxFusionEngine:
    """Fuses independent corner Rx streams without missing corner occupancy."""

    def __init__(self, persistence_seconds: float = 2.5) -> None:
        self.persistence_seconds = persistence_seconds
        self._active_since: Dict[int, float] = {}

    def update(self, rx_scores: Dict[int, float], thresholds: Dict[int, float], timestamp_s: float) -> RoomDecision:
        """Return room occupancy using OR across Rx nodes confirmed over persistence_seconds."""
        confirmed_nodes: Dict[int, float] = {}

        for rx_id, score in rx_scores.items():
            thresh = thresholds.get(rx_id, 0.35)
            if score >= thresh:
                start_t = self._active_since.setdefault(rx_id, timestamp_s)
                if (timestamp_s - start_t) >= self.persistence_seconds:
                    confirmed_nodes[rx_id] = score
            else:
                self._active_since.pop(rx_id, None)

        if not confirmed_nodes:
            max_score = max(rx_scores.values(), default=0.0)
            return RoomDecision(room_occupied=False, active_zone_rx_id=None, max_motion_score=max_score)

        best_rx_id = max(confirmed_nodes, key=lambda k: confirmed_nodes[k])
        return RoomDecision(
            room_occupied=True,
            active_zone_rx_id=best_rx_id,
            max_motion_score=confirmed_nodes[best_rx_id],
        )
