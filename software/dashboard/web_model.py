"""Shared, in-memory receiver state. Serial workers own acquisition, never browser tabs."""

from collections import deque
from threading import RLock
from time import monotonic

from .csi_protocol import router_mac, wifi_channel
from .web_sensing import Detector, aggregate, compact_status


class Receiver:
    def __init__(self, config, persistence):
        self.id = int(config["id"])
        self.detector = Detector(float(config["motion_threshold"]), persistence)
        self.port = self.message = ""
        self.state = "offline"
        self.routers = {}
        self.scan_complete = False
        self.reset()

    def reset(self):
        self.mac = self.channel = None
        self.mgmt = self.data = 0
        self.rf = deque(maxlen=800)
        self.csi = self.csi_time = None
        self.csi_count = 0
        self.arrivals = deque(maxlen=128)
        self.packet = self.packet_time = None
        self.detector.reset()

    def event(self, kind, now, **values):
        if kind == "state":
            state = values["state"]
            if state == "idle" and self.state == "scanning":
                self.scan_complete = not values.get("message")
            if state != self.state and state not in {"live", "status"}:
                self.reset()
            if state in {"offline", "connecting", "scanning"}:
                self.routers.clear()
                self.scan_complete = False
            self.state = state
            self.port = values.get("port", "")
            self.message = values.get("message", "")
        elif kind == "ap":
            self.routers[values["mac"]] = values
        elif kind == "watch":
            self.reset()
            self.mac, self.channel = values["mac"], values["channel"]
        elif kind == "rf":
            counts = (values["mgmt"], values["data"])
            if counts != (self.mgmt, self.data):
                self.mgmt, self.data = counts
                self.rf.append((now - values["age_ms"] / 1000, values["rssi"]))
        elif kind == "csi":
            sample = values["sample"]
            self.csi, self.csi_time = sample, now
            self.csi_count += 1
            self.arrivals.append(now)
            self.detector.feed(sample, now)
            # Older USB firmware only reports RSSI for packets carrying CSI.
            if not self.rf or now - self.rf[-1][0] > 0.1:
                self.rf.append((now, sample.rssi))
        elif kind == "telemetry":
            self.packet, self.packet_time = values["packet"], now

    def snapshot(self, now, operation):
        compact = compact_status(self.packet, self.packet_time, now)
        result = {
            "id": self.id, "port": self.port, "state": self.state, "message": self.message,
            "compact": compact,
        }
        if operation:
            return result
        age = round(now - self.rf[-1][0], 2) if self.rf else None
        result.update(
            mac=self.mac, channel=self.channel, scan_complete=self.scan_complete,
            routers=sorted(self.routers.values(), key=lambda ap: -ap["rssi"]),
            mgmt=self.mgmt, data=self.data,
            rssi=self.rf[-1][1] if self.rf and age < 3 else None,
            rf_age=age,
            history=[[round(now - t, 3), v] for t, v in self.rf if now - t <= 30],
            csi_count=self.csi_count,
            csi_rate=sum(now - t < 3 for t in self.arrivals) / 3,
            csi_age=round(now - self.csi_time, 2) if self.csi_time is not None else None,
            bins=self.csi.amplitudes.round(2).tolist() if self.csi is not None else [],
            first_bin=self.csi.first_bin if self.csi is not None else 0,
            detector=self.detector.snapshot(now),
        )
        return result


class Dashboard:
    def __init__(self, config, transport):
        self.lock = RLock()
        self.transport = transport
        self.persistence = float(config["fusion"]["persistence_seconds"])
        self.receivers = {int(node["id"]): Receiver(node, self.persistence) for node in config["rx_nodes"]}
        if sorted(self.receivers) != [1, 2, 3, 4] or len(config["rx_nodes"]) != 4:
            raise ValueError("Cấu hình cần đúng bốn mã Rx1 đến Rx4.")

    def event(self, rx_id, kind, **values):
        with self.lock:
            self.receivers[rx_id].event(kind, monotonic(), **values)

    def snapshot(self, operation=False):
        ports = self.hub.ports()
        with self.lock:
            now = monotonic()
            rows = [self.receivers[i].snapshot(now, operation) for i in range(1, 5)]
            key = "compact" if operation else "detector"
            result = aggregate({row["id"]: row[key] for row in rows})
            return {"transport": self.transport, "ports": ports, "receivers": rows,
                    "system": result, "persistence": self.persistence}

    def command(self, request):
        if not isinstance(request, dict):
            raise ValueError("Lệnh phải là một đối tượng JSON.")
        rx_id, action = request.get("rx"), request.get("action")
        if type(rx_id) is not int or rx_id not in self.receivers or not isinstance(action, str):
            raise ValueError("Chọn Rx1 đến Rx4 và một lệnh hợp lệ.")
        params = {}
        if action == "watch":
            mac, channel = request.get("mac"), request.get("channel")
            if not isinstance(mac, str) or type(channel) is not int:
                raise ValueError("Cần BSSID và số kênh Wi-Fi.")
            params = {"mac": router_mac(mac), "channel": wifi_channel(str(channel))}
        elif action == "connect":
            port = request.get("port")
            if not isinstance(port, str) or port not in self.hub.ports():
                raise ValueError("Chọn một cổng đang có trên máy chủ.")
            params = {"port": port}
        elif action in {"calibrate", "threshold", "reset"}:
            with self.lock:
                rx = self.receivers[rx_id]
                if action == "threshold":
                    value = request.get("value")
                    if type(value) not in (float, int) or not 0.01 <= value <= 2:
                        raise ValueError("Ngưỡng cần nằm trong khoảng 0,01–2,00.")
                    rx.detector.set_threshold(value)
                elif action == "reset":
                    rx.detector.reset()
                elif rx.state == "live" and rx.mac:
                    rx.detector.calibrate()
                else:
                    raise ValueError(f"Chọn router và bắt đầu thu tại Rx{rx_id} trước khi đo nền.")
            return
        elif action not in {"scan", "disconnect", "stop"}:
            raise ValueError("Lệnh không được hỗ trợ.")
        self.hub.command(rx_id, action, **params)
