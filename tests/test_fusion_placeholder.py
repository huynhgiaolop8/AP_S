"""Unit test skeleton for Multi-Rx fusion logic."""

from software.gateway.fusion_engine import MultiRxFusionEngine


def test_single_corner_rx_triggers_after_persistence() -> None:
    engine = MultiRxFusionEngine(persistence_seconds=2.0)
    thresholds = {1: 0.35, 2: 0.35, 3: 0.35}

    # Instant spike at t=0.0 should NOT trigger immediately
    d0 = engine.update({1: 0.60, 2: 0.10, 3: 0.10}, thresholds, timestamp_s=0.0)
    assert not d0.room_occupied

    # Sustained activity at Rx1 after 2.1s SHOULD trigger without requiring Rx2/Rx3
    d1 = engine.update({1: 0.58, 2: 0.10, 3: 0.10}, thresholds, timestamp_s=2.1)
    assert d1.room_occupied
    assert d1.active_zone_rx_id == 1
