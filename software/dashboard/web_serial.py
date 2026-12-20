"""Local receiver transports. Only the worker touches serial handles and emits events."""

from collections import Counter
from contextlib import suppress
from functools import partial
import math
import re
from secrets import token_hex
from threading import Event, Lock, Thread
from time import monotonic

import serial
from serial.tools.list_ports import comports

from software.gateway.rs485_protocol import RxTelemetry, parse_data_frame
from software.gateway.rx_reader import RS485MasterPoller
from .csi_protocol import LineReader, parse_sample, router_mac, wifi_channel


RX_IDS = range(1, 5)
# Common ESP32 USB bridges. Other enumerated ports require an explicit selection.
AUTO_USB_IDS = {
    (0x1A86, 0x55D3), (0x1A86, 0x55D4), (0x1A86, 0x7523),
    (0x10C4, 0xEA60), (0x0403, 0x6001), (0x303A, 0x1001),
}

_ISAC_LOG = re.compile(
    r"ISAC_RX:\s*\[Rx([1-4])\] OCC=([01]) score=(\d+(?:\.\d+)?) "
    r"\| pkt_s=(\d+) pkt_c=(\d+) \| RSSI=(-?\d+) SNR=(-?\d+(?:\.\d+)?)dB PRR=(\d+)%"
)


def _telemetry(line):
    """Accept the USB debug summary or the same checked packet as the bus."""
    if line.startswith("$DATA,"):
        return parse_data_frame(line)
    match = _ISAC_LOG.search(line)
    if not match:
        return None
    rx, occupied, score, sensing, comm, rssi, snr, prr = match.groups()
    if not (-128 <= int(rssi) <= 0 and int(prr) <= 100
            and math.isfinite(float(score)) and math.isfinite(float(snr))):
        return None
    return RxTelemetry(
        rx_id=int(rx), mode="ISAC_RX", occupied=occupied == "1", motion_score=float(score),
        best_state=0, comm_state=0, rssi=int(rssi), snr_db=float(snr), prr=int(prr) / 100,
        sensing_pkts=int(sensing), comm_pkts=int(comm),
    )


class _Receiver:
    """Protocol state of one explicitly assigned or auto-detected UART."""

    def __init__(self, rx_id, name, identity, on_event):
        self.rx_id = rx_id
        self.name = name
        self.identity = identity
        self.emit = partial(on_event, rx_id)
        self.port = None
        self.reader = LineReader()
        self.state = "connecting"
        self.pending = None
        self.session = ""
        self.target = None
        self.counts = (0, 0)
        self.next_poll = 0.0

    def change(self, state, message=""):
        self.state = state
        self.emit("state", state=state, port=self.name, message=message)

    def open(self):
        self.change("connecting")
        self.port = serial.Serial(port=None, baudrate=115200, timeout=0, write_timeout=0.1)
        self.port.dtr = False
        self.port.rts = False
        self.port.port = self.name
        self.port.open()
        self.port.reset_input_buffer()
        self.deadline = monotonic() + 8

    def send(self, command):
        frame = (command + "\n").encode("ascii")
        if self.port.write(frame) != len(frame):
            raise OSError("Gửi lệnh USB chưa hoàn tất.")

    def close(self, message):
        if self.port is not None:
            if self.state in {"scanning", "starting", "live"}:
                with suppress(OSError):
                    self.send("STOP")
            with suppress(OSError):
                self.port.close()
        self.change("offline", message)

    def control(self, action, target):
        self.session = token_hex(4)
        self.target = target
        self.counts = (0, 0)
        self.deadline = monotonic() + 8
        if action == "stop":
            self.send("STOP")
            self.change("idle")
            self.next_poll = 0
        elif action == "scan":
            self.change("scanning")
            self.send(f"SCAN {self.session}")
        elif action == "watch":
            self.change("starting")
            mac, channel = target
            self.send(f"WATCH {self.session} {mac} {channel}")

    def poll(self):
        size = min(self.port.in_waiting, 8192)
        if size:
            for line in self.reader.feed(self.port.read(size)):
                try:
                    self.receive(line)
                except (ValueError, OverflowError):
                    # Truncated/invalid frames must never keep an offline receiver alive.
                    continue
        now = monotonic()
        if now >= self.deadline:
            raise TimeoutError("ESP32 không phản hồi. Kiểm tra cổng và firmware.")
        if now >= self.next_poll:
            if self.state in {"connecting", "idle"}:
                self.send("HELLO")
                self.next_poll = now + (0.6 if self.state == "connecting" else 2)
            elif self.state == "live":
                # Up to 20 snapshots/s leaves headroom for RF+CSI at 115200 baud.
                self.send(f"READ {self.session}")
                self.next_poll = now + 0.05

    def receive(self, line):
        now = monotonic()
        if self.state in {"connecting", "idle"} and line == "CSI_MONITOR 1":
            self.deadline = now + 6
            if self.state != "idle":
                self.change("idle")
            return
        if self.state in {"connecting", "status"}:
            packet = _telemetry(line)
            if packet is None:
                return
            if packet.rx_id != self.rx_id:
                raise OSError(f"Bo báo Rx{packet.rx_id}. Hãy gán {self.name} cho đúng Rx.")
            if self.state != "status":
                self.change("status")
            self.deadline = now + 5
            self.emit("telemetry", packet=packet)
            return

        fields = line.split()
        if len(fields) < 2 or fields[1] != self.session:
            return
        kind, args = fields[0], fields[2:]
        if kind == "ERR":
            self.session = ""
            self.deadline = now + 6
            self.change("idle", f"ESP32 từ chối lệnh ({' '.join(args)}).")
        elif self.state == "scanning" and kind == "AP" and len(args) == 4:
            mac = router_mac(args[0])
            channel, rssi = wifi_channel(args[1]), int(args[2])
            if not -128 <= rssi <= 0 or len(args[3]) > 64:
                return
            ssid = "" if args[3] == "-" else bytes.fromhex(args[3]).decode("utf8", "replace")
            ssid = "".join(c if c.isprintable() else " " for c in ssid)
            self.emit("ap", mac=mac, channel=channel, rssi=rssi, ssid=ssid)
        elif self.state == "scanning" and kind == "END" and not args:
            self.session = ""
            self.deadline = now + 6
            self.change("idle")
        elif self.state == "starting" and kind == "OK" and len(args) == 2:
            if (router_mac(args[0]), wifi_channel(args[1])) == self.target:
                self.deadline = now + 3
                self.next_poll = 0
                self.change("live")
                self.emit("watch", mac=self.target[0], channel=self.target[1])
        elif self.state == "live" and kind == "WAIT" and not args:
            self.deadline = now + 3
        elif self.state == "live" and kind == "RF" and len(args) == 4:
            mgmt, data, rssi, age = map(int, args)
            if not (0 <= min(mgmt, data, age) and max(mgmt, data, age) <= 0xFFFFFFFF
                    and -128 <= rssi <= 0):
                return
            if self.counts != (mgmt, data) and (mgmt or data):
                self.counts = mgmt, data
                self.emit("rf", mgmt=mgmt, data=data, rssi=rssi, age_ms=age)
        elif self.state == "live" and kind == "CSI" and len(args) == 6:
            if (router_mac(args[0]), wifi_channel(args[1])) == self.target:
                sample = parse_sample(args[2:])
                self.deadline = now + 3
                self.emit("csi", sample=sample)


class _Worker:
    def __init__(self, on_event):
        self._emit = on_event
        self._stop = Event()
        self._thread = Thread(target=self._run, name=type(self).__name__, daemon=True)

    def start(self):
        self._thread.start()

    def close(self):
        self._stop.set()
        if self._thread.is_alive():
            self._thread.join()


class SerialHub(_Worker):
    """One owner of all USB handles. HTTP callers only submit validated commands."""

    def __init__(self, on_event, *, auto_connect=True):
        super().__init__(on_event)
        self._auto_connect = auto_connect
        self._lock = Lock()
        self._devices = {}
        self._links = {}
        self._remembered = {}
        self._shared_serials = {}
        self._disabled = set()
        self._retry = {}

    def ports(self):
        with self._lock:
            return list(self._devices)

    def _assign(self, rx_id, name):
        key = self._devices[name]
        # A manual reassignment supersedes an absent device's former reservation.
        for previous, slot in list(self._remembered.items()):
            if slot == rx_id and previous != key:
                del self._remembered[previous]
                self._disabled.add(previous)
        self._links[rx_id] = _Receiver(rx_id, name, key, self._emit)
        self._remembered[key] = rx_id
        self._disabled.discard(key)
        self._retry.pop(key, None)

    def command(self, rx_id, action, *, port="", mac="", channel=1):
        if type(rx_id) is not int or rx_id not in RX_IDS:
            raise ValueError("Chọn Rx1 đến Rx4.")
        with self._lock:
            if self._stop.is_set():
                raise ValueError("Máy chủ đang đóng cổng USB.")
            link = self._links.get(rx_id)
            if action == "connect":
                if not isinstance(port, str) or port not in self._devices:
                    raise ValueError("Hãy chọn một cổng đang có trên máy.")
                if link or any(other.name == port or other.identity == self._devices[port]
                               for other in self._links.values()):
                    raise ValueError("Rx hoặc cổng đang sử dụng. Ngắt kết nối trước khi gán lại.")
                self._assign(rx_id, port)
                return
            if not link:
                raise ValueError(f"Rx{rx_id} chưa kết nối.")
            if action == "disconnect":
                self._disabled.add(link.identity)
                link.pending = ("disconnect", None)
                return
            if action not in ("scan", "watch", "stop"):
                raise ValueError("Lệnh USB không hợp lệ.")
            if link.pending or link.state not in {"idle", "live"}:
                raise ValueError("Rx chưa sẵn sàng nhận lệnh đo CSI.")
            target = None
            if action == "watch":
                if not isinstance(mac, str):
                    raise ValueError("BSSID không hợp lệ.")
                target = router_mac(mac), wifi_channel(str(channel))
            link.pending = (action, target)

    def _discover(self, now):
        try:
            ports = sorted(comports())
        except OSError:
            return
        # Some bridges report identical serials. Keep the original port's key
        # stable when a duplicate appears or disappears during acquisition.
        counts = Counter((p.vid, p.pid, p.serial_number) for p in ports)
        devices = {}
        for p in ports:
            key = (p.vid, p.pid, p.serial_number)
            if p.serial_number and counts[key] > 1 and key not in self._shared_serials:
                self._shared_serials[key] = next(
                    (name for name, old_key in self._devices.items() if key == old_key), None
                )
            if not p.serial_number or self._shared_serials.get(key, p.device) != p.device:
                key = (*key, p.device)
            devices[p.device] = key
        with self._lock:
            self._devices = devices
            active = set(devices.values())
            self._retry = {key: t for key, t in self._retry.items() if key in active}
            for port in ports:
                key = devices[port.device]
                if key in self._disabled or now < self._retry.get(key, 0):
                    continue
                if any(link.name == port.device or link.identity == key for link in self._links.values()):
                    continue
                rx_id = self._remembered.get(key)
                if rx_id is None:
                    if not self._auto_connect or (port.vid, port.pid) not in AUTO_USB_IDS:
                        continue
                    rx_id = next((i for i in RX_IDS if i not in self._links
                                  and i not in self._remembered.values()), None)
                if rx_id and rx_id not in self._links:
                    self._assign(rx_id, port.device)

    def _tick(self):
        with self._lock:
            links = list(self._links.values())
        for link in links:
            with self._lock:
                pending = link.pending
                present = self._devices.get(link.name) == link.identity
            try:
                if not present:
                    message = "Đã rút cáp USB."
                elif pending and pending[0] == "disconnect":
                    message = ""
                else:
                    if link.port is None:
                        link.open()
                    if pending:
                        link.control(*pending)
                        with self._lock:
                            if link.pending is pending:
                                link.pending = None
                    link.poll()
                    continue
            except (OSError, ValueError) as exc:
                message = f"{link.name}: {exc}"
                # Suppress repeated HELLO probes on an unrecognized USB adapter.
                failed_probe = link.state == "connecting" and link.port is not None and link.port.is_open
                self._retry[link.identity] = float("inf") if failed_probe else monotonic() + 5
            with self._lock:
                if self._retry.get(link.identity) == float("inf"):
                    self._remembered.pop(link.identity, None)
                del self._links[link.rx_id]
            link.close(message)

    def _run(self):
        next_check = 0.0
        try:
            while not self._stop.is_set():
                now = monotonic()
                if now >= next_check:
                    self._discover(now)
                    next_check = now + 1
                self._tick()
                self._stop.wait(0.01)
        finally:
            for link in self._links.values():
                link.close("")


class RS485Hub(_Worker):
    """Optional shared bus. Only the configured poller issues bus commands."""

    def __init__(self, on_event, *, port, baudrate=115200, reply_timeout_ms=120, poll_interval_ms=100):
        super().__init__(on_event)
        self.port = port
        self.poller = RS485MasterPoller(port, baudrate, reply_timeout_ms)
        self.interval = poll_interval_ms / 1000
        self._online = {}

    def ports(self):
        return [self.port]

    def command(self, rx_id, action, **kwargs):
        raise ValueError("Chế độ RS485 chỉ nhận trạng thái đã xử lý từ MCU.")

    def _state(self, rx_id, online, message=""):
        if self._online.get(rx_id) != (online, message):
            self._online[rx_id] = online, message
            self._emit(rx_id, "state", state="status" if online else "offline",
                       port=self.port, message=message)

    def _run(self):
        while not self._stop.is_set():
            try:
                self.poller.open()
                last_seen = {}
                while not self._stop.is_set():
                    for rx_id in RX_IDS:
                        if self._stop.is_set():
                            break
                        packet = self.poller.poll_node(rx_id)
                        now = monotonic()
                        if packet is not None:
                            last_seen[rx_id] = now
                            self._state(rx_id, True)
                            self._emit(rx_id, "telemetry", packet=packet)
                        elif rx_id not in last_seen or now - last_seen[rx_id] >= 3:
                            self._state(rx_id, False, "Đang chờ phản hồi RS485.")
                    self._stop.wait(self.interval)
            except (OSError, ValueError) as exc:
                for rx_id in RX_IDS:
                    self._state(rx_id, False, f"{self.port}: {exc}")
            finally:
                with suppress(OSError):
                    self.poller.close()
            self._stop.wait(3)
