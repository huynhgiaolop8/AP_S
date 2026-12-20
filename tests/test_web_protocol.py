"""Compact MCU status packets for the web dashboard."""

import json

import pytest

from software.gateway.rs485_protocol import compute_xor_checksum, parse_data_frame


def _frame(data):
    payload = "DATA," + json.dumps(data, separators=(",", ":"))
    return f"${payload}*{compute_xor_checksum(payload)}\r\n"


@pytest.mark.parametrize("flag", [0, "0", False, 1, "1", True])
def test_status_only_frame(flag):
    packet = parse_data_frame(_frame({"rx_id": 4, "occupied": flag}))
    assert packet is not None
    assert packet.occupied is (flag in (1, "1"))
    assert packet.sensing_pkts is None
    assert {"motion_score", "rssi", "prr", "snr_db", "pkt_s"} <= packet.absent_metrics


def test_explicit_zero_metrics_are_present():
    packet = parse_data_frame(_frame({
        "rx_id": "3", "occupied": 0, "rssi": -90, "pkt_s": 0, "pkt_c": 5,
        "motion_score": 0, "prr": 0, "snr_db": 0,
    }))
    assert packet is not None
    assert packet.absent_metrics == {"best_state", "comm_state"}
    assert packet.sensing_pkts == 0


@pytest.mark.parametrize("patch", [
    {"rx_id": 0}, {"rx_id": False}, {"rx_id": 1.5}, {"rx_id": 256},
    {"occupied": None}, {"occupied": "yes"}, {"occupied": 2},
    {"motion_score": float("nan")}, {"motion_score": -0.1}, {"motion_score": 10**320},
    {"snr_db": float("inf")}, {"prr": 1.1}, {"prr": True}, {"rssi": -129},
    {"pkt_s": -1}, {"pkt_s": 2**32}, {"pkt_c": float("inf")},
])
def test_invalid_compact_packets_are_dropped(patch):
    assert parse_data_frame(_frame({"rx_id": 1, "occupied": 0, **patch})) is None


def test_missing_status_and_non_objects_are_dropped():
    assert parse_data_frame(_frame({"rx_id": 1})) is None
    assert parse_data_frame(_frame([])) is None
