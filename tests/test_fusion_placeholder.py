"""Legacy unit test updated to match RxTelemetry input in MultiRxFusionEngine."""

from software.gateway.fusion_engine import MultiRxFusionEngine
from software.gateway.rs485_protocol import RxTelemetry


def test_single_corner_rx_triggers_after_persistence() -> None:
    engine = MultiRxFusionEngine(persistence_seconds=2.0)
    thresholds = {1: 0.35, 2: 0.35, 3: 0.35}

    pkt_hot = RxTelemetry(1, "dual", True, 0.60, 2, 0, -55, 21.0, 0.92)
    pkt_calm2 = RxTelemetry(2, "dual", False, 0.10, 0, 0, -49, 27.0, 0.98)
    pkt_calm3 = RxTelemetry(3, "dual", False, 0.10, 0, 0, -50, 26.0, 0.97)

    d0 = engine.update({1: pkt_hot, 2: pkt_calm2, 3: pkt_calm3}, thresholds, timestamp_s=0.0)
    assert not d0.room_occupied

    d1 = engine.update({1: pkt_hot, 2: pkt_calm2, 3: pkt_calm3}, thresholds, timestamp_s=2.1)
    assert d1.room_occupied
    assert d1.active_zone_rx_id == 1
