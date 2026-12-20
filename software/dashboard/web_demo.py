"""Opt-in test bench. This transport never enumerates or opens serial ports."""

from threading import Event, RLock, Thread
from time import monotonic

import numpy as np

from software.gateway.rx_reader import SimulatedRxPoller
from .csi_protocol import Sample


class DemoHub:
    NETWORKS = [
        ("ISAC Lab", "02:00:00:00:01:01", 1),
        ("ISAC Lab 2", "02:00:00:00:02:06", 6),
    ]

    def __init__(self, on_event):
        self.emit = on_event
        self.stopped = Event()
        self.lock = RLock()
        self.worker = Thread(target=self.run, daemon=True)
        self.ports_by_id = {}
        self.start_times = {}
        self.poller = SimulatedRxPoller()

    def ports(self):
        return [f"USB-{i}" for i in range(1, 5)]

    def start(self):
        for i, port in enumerate(self.ports(), 1):
            self.command(i, "connect", port=port)
            self.command(i, "scan")
            _, mac, channel = self.NETWORKS[0]
            self.command(i, "watch", mac=mac, channel=channel)
        self.worker.start()

    def close(self):
        self.stopped.set()
        if self.worker.is_alive():
            self.worker.join()

    def command(self, rx_id, action, *, port="", mac="", channel=1):
        with self.lock:
            if action == "connect":
                if port in self.ports_by_id.values() or rx_id in self.ports_by_id:
                    raise ValueError("Cổng hoặc Rx đang được sử dụng.")
                self.ports_by_id[rx_id] = port
            elif rx_id not in self.ports_by_id:
                raise ValueError("Hãy kết nối Rx trước.")
            self.start_times.pop(rx_id, None)
            if action == "disconnect":
                del self.ports_by_id[rx_id]
                self.emit(rx_id, "state", state="offline")
                return
            port = self.ports_by_id[rx_id]
            if action == "scan":
                self.emit(rx_id, "state", state="scanning", port=port)
                for ssid, bssid, ch in self.NETWORKS:
                    self.emit(rx_id, "ap", ssid=ssid, mac=bssid, channel=ch, rssi=-40-rx_id*4-ch)
            if action == "watch":
                self.emit(rx_id, "state", state="live", port=port)
                self.emit(rx_id, "watch", mac=mac, channel=channel)
                self.start_times[rx_id] = monotonic()
            else:
                self.emit(rx_id, "state", state="idle", port=port)

    def run(self):
        rng = np.random.default_rng(17)
        bins = np.arange(64)
        while not self.stopped.wait(0.1):
            with self.lock:
                packets = self.poller.poll_all(list(self.ports_by_id))
                for i, packet in packets.items():
                    self.emit(i, "telemetry", packet=packet)
                    if i not in self.start_times:
                        continue
                    elapsed = monotonic() - self.start_times[i]
                    rssi = round(packet.rssi + rng.normal(0, 1.4))
                    amp = 23 + 7 * np.sin(bins / 6 + i) + 3 * np.cos(bins / 2.7)
                    if packet.occupied:
                        amp *= 1.6 + 0.08 * np.sin(elapsed * 4 + bins)
                    amp = np.maximum(0, amp + rng.normal(0, 0.85, 64))
                    amp[27:38] = amp[0] = 0
                    self.emit(i, "rf", mgmt=int(elapsed*10), data=int(elapsed*36), rssi=rssi, age_ms=0)
                    self.emit(i, "csi", sample=Sample(rssi, 0, amp))
