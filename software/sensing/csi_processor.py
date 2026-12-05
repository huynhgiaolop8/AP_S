"""Offline and Gateway CSI Signal Processing (Parsing, Hampel, Bandpass, Baseline)."""

from typing import Optional
import numpy as np
from scipy import signal


def parse_esp32_csi_iq(raw_iq: np.ndarray, first_word_invalid: bool = False) -> np.ndarray:
    """Convert ESP32 interleaved int8 (imag, real) array into complex subcarrier vector."""
    arr = np.asarray(raw_iq, dtype=np.float32)
    if first_word_invalid and arr.size > 4:
        arr = arr[4:]
    even_len = (arr.size // 2) * 2
    if even_len == 0:
        return np.array([], dtype=np.complex64)
    arr = arr[:even_len].reshape(-1, 2)
    imag = arr[:, 0]
    real = arr[:, 1]
    return real + 1j * imag


def compute_amplitudes(iq_matrix: np.ndarray, trim_guard: bool = True) -> np.ndarray:
    """Return subcarrier amplitudes with optional removal of edge guard subcarriers."""
    amps = np.abs(iq_matrix)
    if trim_guard and amps.ndim == 2 and amps.shape[1] > 12:
        return amps[:, 2:-2]
    if trim_guard and amps.ndim == 1 and amps.size > 12:
        return amps[2:-2]
    return amps


def hampel_filter(x: np.ndarray, window_size: int = 5, n_sigmas: float = 3.0) -> np.ndarray:
    """Remove sharp impulse outliers from a 1D or 2D (frames x subcarriers) CSI time series."""
    out = np.array(x, dtype=np.float64, copy=True)
    if out.ndim == 1:
        out = out[:, None]
        squeeze = True
    else:
        squeeze = False

    n_frames, _ = out.shape
    half = window_size // 2
    k_mad = 1.4826  # Scale factor for Gaussian-consistent MAD

    for i in range(n_frames):
        lo = max(0, i - half)
        hi = min(n_frames, i + half + 1)
        win = out[lo:hi, :]
        med = np.median(win, axis=0)
        mad = k_mad * np.median(np.abs(win - med), axis=0)
        mask = np.abs(out[i, :] - med) > (n_sigmas * np.maximum(mad, 1e-9))
        out[i, mask] = med[mask]

    return out[:, 0] if squeeze else out


def bandpass_filter(
    x: np.ndarray,
    fs_hz: float,
    lowcut_hz: float = 0.2,
    highcut_hz: float = 5.0,
    order: int = 2,
) -> np.ndarray:
    """Apply zero-phase Butterworth bandpass isolating 0.2-5 Hz human motion/breathing."""
    arr = np.asarray(x, dtype=np.float64)
    nyq = 0.5 * fs_hz
    if nyq <= highcut_hz or arr.shape[0] < 12:
        # Fallback to mean-centered signal when sampling rate or window length is too small
        return arr - np.mean(arr, axis=0, keepdims=True)

    sos = signal.butter(
        order,
        [lowcut_hz / nyq, highcut_hz / nyq],
        btype="bandpass",
        output="sos",
    )
    return signal.sosfiltfilt(sos, arr, axis=0)


class BaselineCalibrator:
    """Stores empty-room subcarrier standard deviations for normalized motion scoring."""

    def __init__(self) -> None:
        self.baseline_std: Optional[np.ndarray] = None

    def fit(self, empty_amplitudes: np.ndarray, fs_hz: float = 20.0) -> None:
        cleaned = hampel_filter(empty_amplitudes)
        filtered = bandpass_filter(cleaned, fs_hz=fs_hz)
        std = np.std(filtered, axis=0)
        self.baseline_std = np.maximum(std, 1e-3)

    def score_window(self, amplitudes_window: np.ndarray, fs_hz: float = 20.0) -> float:
        if amplitudes_window.size == 0:
            return 0.0
        cleaned = hampel_filter(amplitudes_window)
        filtered = bandpass_filter(cleaned, fs_hz=fs_hz)
        win_std = np.std(filtered, axis=0)
        if self.baseline_std is None:
            return float(np.mean(win_std))
        return float(np.mean(win_std / self.baseline_std))
