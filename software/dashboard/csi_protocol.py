"""Line framing and validation for the ESP32-S3 USB CSI monitor."""

from dataclasses import dataclass
import re

import numpy as np

from software.sensing.csi_processor import compute_amplitudes, parse_esp32_csi_iq


def router_mac(value: str) -> str:
    mac = value.strip().lower().replace("-", ":")
    if (not re.fullmatch(r"(?:[0-9a-f]{2}:){5}[0-9a-f]{2}", mac)
            or int(mac[:2], 16) & 1 or mac == "00:00:00:00:00:00"):
        raise ValueError("Nhập BSSID unicast hợp lệ, ví dụ 02:11:22:33:44:55.")
    return mac


def wifi_channel(value: str) -> int:
    if not re.fullmatch(r"(?:[1-9]|1[0-3])", value.strip()):
        raise ValueError("Chọn kênh Wi-Fi từ 1 đến 13.")
    return int(value)


class LineReader:
    """Keep partial UART lines across Tk ticks. Discard an entire oversized line."""

    def __init__(self):
        self.partial = b""
        self.discarding = False

    def feed(self, chunk: bytes):
        parts = chunk.split(b"\n")
        for index, part in enumerate(parts):
            self.partial += part
            if len(self.partial) > 512:
                self.discarding = True
                self.partial = b""
            if index == len(parts) - 1:
                break
            if not self.discarding and self.partial.isascii():
                yield self.partial.rstrip(b"\r").decode("ascii")
            self.partial = b""
            self.discarding = False


@dataclass(frozen=True)
class Sample:
    rssi: int
    first_bin: int
    amplitudes: np.ndarray


def parse_sample(fields: list[str]) -> Sample:
    rssi, invalid, length, encoded = fields
    size = int(length)
    if (invalid not in {"0", "1"} or not -128 <= int(rssi) <= 0
            or not (4 * int(invalid) < size <= 128) or size % 2
            or len(encoded) != 2 * size):
        raise ValueError("Khung CSI không hợp lệ.")
    iq = np.frombuffer(bytes.fromhex(encoded), dtype=np.int8)
    vec = parse_esp32_csi_iq(iq, first_word_invalid=invalid == "1")
    return Sample(int(rssi), 2 * int(invalid), compute_amplitudes(vec, trim_guard=False))
