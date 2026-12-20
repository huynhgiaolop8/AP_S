"""Unit tests for RS485 protocol framing, CSI DSP preprocessing, and Multi-Rx fusion."""

import numpy as np

from software.gateway.fusion_engine import MultiRxFusionEngine
from software.gateway.rs485_protocol import (
    RxTelemetry,
    build_poll_frame,
    compute_xor_checksum,
    parse_data_frame,
)
from software.sensing.csi_processor import (
    BaselineCalibrator,
    bandpass_filter,
    compute_amplitudes,
    hampel_filter,
    parse_esp32_csi_iq,
)


def test_rs485_poll_and_data_checksum_validation() -> None:
    poll = build_poll_frame(2).decode("ascii")
    assert poll.startswith("@POLL,2*")
    assert poll.endswith("\n")

    payload = (
        'DATA,{"rx_id":1,"mode":"dual","occupied":1,"motion_score":0.512,'
        '"best_state":3,"comm_state":0,"rssi":-55,"snr_db":23.4,"prr":0.94}'
    )
    cs = compute_xor_checksum(payload)
    valid_line = f"${payload}*{cs}\n"
    parsed = parse_data_frame(valid_line)
    assert parsed is not None
    assert parsed.rx_id == 1
    assert parsed.occupied is True
    assert parsed.best_state == 3
    assert parsed.snr_db == 23.4

    # Simulate Cat6 cable EMI flipping 1 character in payload -> must reject
    corrupted_line = valid_line.replace("0.512", "9.512")
    assert parse_data_frame(corrupted_line) is None


def test_csi_iq_hampel_bandpass_and_baseline() -> None:
    # 128 bytes = 64 IQ pairs; prepend 4 garbage bytes and mark first_word_invalid=True
    rng = np.random.default_rng(42)
    iq_bytes = rng.integers(-20, 20, size=132, dtype=np.int8)
    complex_vec = parse_esp32_csi_iq(iq_bytes, first_word_invalid=True)
    assert complex_vec.shape == (64,)

    # Trim guard subcarriers (64 -> 60 subcarriers)
    amps = compute_amplitudes(complex_vec, trim_guard=True)
    assert amps.shape == (60,)

    # Hampel outlier suppression on a 1D signal spike
    sig = np.ones(15, dtype=np.float64)
    sig[7] = 50.0
    cleaned = hampel_filter(sig, window_size=5, n_sigmas=3.0)
    assert cleaned[7] < 5.0

    # Bandpass + BaselineCalibrator separates calm room vs 1 Hz human motion
    t = np.linspace(0.0, 4.0, 80, endpoint=False)  # fs = 20 Hz
    empty_room = 10.0 + 0.05 * rng.normal(size=(80, 16))
    human_motion = 10.0 + 1.5 * np.sin(2 * np.pi * 1.0 * t)[:, None] + 0.05 * rng.normal(size=(80, 16))

    cal = BaselineCalibrator()
    cal.fit(empty_room, fs_hz=20.0)
    score_empty = cal.score_window(empty_room, fs_hz=20.0)
    score_human = cal.score_window(human_motion, fs_hz=20.0)
    assert score_human > score_empty * 5.0

    bp = bandpass_filter(human_motion, fs_hz=20.0)
    assert bp.shape == human_motion.shape


def test_fusion_single_corner_and_comm_metrics() -> None:
    engine = MultiRxFusionEngine(persistence_seconds=2.0, empty_hold_seconds=5.0)
    thresholds = {1: 0.35, 2: 0.35, 3: 0.35, 4: 0.35}

    def make_pkt(rx_id: int, score: float, snr: float, prr: float) -> RxTelemetry:
        return RxTelemetry(
            rx_id=rx_id,
            mode="dual",
            occupied=(score >= 0.35),
            motion_score=score,
            best_state=2,
            comm_state=0,
            rssi=-55,
            snr_db=snr,
            prr=prr,
        )

    # Spike at t=0s should wait for persistence
    d0 = engine.update(
        {4: make_pkt(4, 0.70, 20.0, 0.90), 2: make_pkt(2, 0.10, 26.0, 0.98)},
        thresholds,
        timestamp_s=0.0,
    )
    assert not d0.room_occupied

    # Confirmed at t=2.1s even though only Rx4 (4th corner) sees the corner person
    d1 = engine.update(
        {
            1: make_pkt(1, 0.10, 26.0, 0.98),
            2: make_pkt(2, 0.10, 26.0, 0.98),
            3: make_pkt(3, 0.10, 26.0, 0.98),
            4: make_pkt(4, 0.65, 20.0, 0.90),
        },
        thresholds,
        timestamp_s=2.1,
    )
    assert d1.room_occupied
    assert d1.active_zone_rx_id == 4
    assert d1.rx_online_count == 4
    assert d1.comm_mean_snr_db == 24.5
    assert abs(d1.comm_mean_prr - 0.96) < 1e-6

    # Brief pause at t=4.0s stays occupied due to empty_hold_seconds=5.0
    d2 = engine.update(
        {1: make_pkt(1, 0.05, 25.0, 0.98), 2: make_pkt(2, 0.05, 27.0, 0.99)},
        thresholds,
        timestamp_s=4.0,
    )
    assert d2.room_occupied

    # After hold expires (t=7.5s), returns to empty
    d3 = engine.update(
        {1: make_pkt(1, 0.05, 25.0, 0.98), 2: make_pkt(2, 0.05, 27.0, 0.99)},
        thresholds,
        timestamp_s=7.5,
    )
    assert not d3.room_occupied
