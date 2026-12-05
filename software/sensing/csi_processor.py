"""CSI preprocessing stub for baseline calibration and bandpass filtering."""

import numpy as np


def compute_amplitudes(iq_array: np.ndarray) -> np.ndarray:
    """Convert interleaved I/Q CSI samples to subcarrier amplitudes."""
    # TODO: Handle ESP32-S3 CSI byte layout (imaginary, real pairs per subcarrier)
    return np.abs(iq_array)


def compute_motion_score(amplitudes_window: np.ndarray, baseline_std: np.ndarray) -> float:
    """Compute normalized variance score across subcarriers against empty-room baseline."""
    if amplitudes_window.size == 0:
        return 0.0
    # TODO: Apply Hampel outlier removal and 0.2-5 Hz Butterworth bandpass filter (scipy.signal)
    current_std = np.std(amplitudes_window, axis=0)
    safe_base = np.where(baseline_std > 1e-6, baseline_std, 1.0)
    return float(np.mean(current_std / safe_base))
