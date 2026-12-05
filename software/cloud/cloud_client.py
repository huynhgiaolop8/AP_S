"""MQTT / HTTP Cloud publisher stub routed through Gateway -> Modem 2 (Tx2)."""

import json
from typing import Optional


class SmartRoomCloudClient:
    """Publishes lightweight room occupancy & lighting states without touching Rx RF antennas."""

    def __init__(self, broker_host: str, broker_port: int = 1883, enabled: bool = False) -> None:
        self.broker_host = broker_host
        self.broker_port = broker_port
        self.enabled = enabled

    def publish_room_state(self, occupied: bool, active_zone_rx_id: Optional[int]) -> None:
        """Send compact JSON state to Cloud / smart lighting controller."""
        payload = {
            "room_occupied": occupied,
            "active_zone_rx_id": active_zone_rx_id,
            "light_on": occupied,
        }
        if not self.enabled:
            return
        # TODO: Connect via paho.mqtt.client and publish json.dumps(payload)
        _ = json.dumps(payload)
