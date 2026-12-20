"""Regression coverage for idle, intermittent and mixed-format receivers."""

import numpy as np
import pytest

from software.dashboard.csi_protocol import Sample
from software.dashboard.web_sensing import Detector, aggregate, compact_status
from software.gateway.rs485_protocol import compute_xor_checksum, parse_data_frame


def frame(value, first=0):
    bins = np.full(64, value, dtype=float)
    bins[0:2] = 128
    bins[27:38] = 128
    return Sample(-53, first, bins[first:])


def test_detector_needs_fresh_frames_and_persistent_motion():
    detector = Detector()
    assert detector.snapshot(0)["occupied"] is None
    detector.calibrate()
    detector.feed(Sample(-53, 0, np.ones(4)), 0)
    detector.feed(frame(0), 0)
    assert detector.snapshot(0)["progress"] == 0
    for i in range(30):
        detector.feed(frame(10, 2 * (i % 2)), i / 5)
    assert detector.snapshot(6)["state"] == "waiting"
    for i in range(5):
        detector.feed(frame(10), 6 + i / 5)
    assert detector.snapshot(7)["score"] == 0
    assert detector.snapshot(7)["occupied"] is False
    for i in range(5):
        detector.feed(frame(15), 7 + i / 5)
    # Even if multiple clients poll, a single burst cannot confirm occupancy.
    assert detector.snapshot(10)["occupied"] is False
    assert detector.snapshot(11)["occupied"] is None
    for i in range(20):
        detector.feed(frame(15), 12 + i / 5)
    result = detector.snapshot(16)
    assert result["occupied"] is True and result["score"] == pytest.approx(0.5)
    detector.set_threshold(0.6)
    assert detector.snapshot(16)["occupied"] is None
    for i in range(20):
        detector.feed(frame(15), 16 + i / 5)
    assert detector.snapshot(20)["occupied"] is False
    detector.reset()
    assert detector.snapshot(20)["history"] == []
    assert detector.snapshot(20)["state"] == "uncalibrated"
    for value in (0, 3, True, float("nan")):
        with pytest.raises(ValueError):
            detector.set_threshold(value)


def test_compact_reports_system_missing_data_and_stale_status():
    def report(body, now=2):
        payload = 'DATA,{"rx_id":1,' + body + '}'
        packet = parse_data_frame(f"${payload}*{compute_xor_checksum(payload)}")
        assert packet is not None
        return compact_status(packet, 1, now)

    idle = report('"occupied":0,"pkt_s":0')
    quiet = report('"occupied":0,"pkt_s":4,"motion_score":0.02')
    motion = report('"occupied":1')
    stale = report('"occupied":1,"motion_score":0.7', now=4)
    assert idle["occupied"] is None and idle["rssi"] is None
    assert motion["score"] is None and motion["occupied"] is True
    assert stale["state"] == "stale" and stale["occupied"] is None
    assert aggregate({1: stale, 2: quiet})["occupied"] is None
    assert aggregate({1: idle, 2: quiet})["occupied"] is None
    assert aggregate({1: quiet})["occupied"] is False
    result = aggregate({1: idle, 2: quiet, 3: motion})
    assert result["ready"] == 2 and result["active"] == [3] and result["occupied"] is True
