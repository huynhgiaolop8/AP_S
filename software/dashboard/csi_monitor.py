"""Run from the repository root with python -m software.dashboard.csi_monitor."""

from collections import deque
import math
import re
from secrets import token_hex
from time import monotonic
import tkinter as tk
from tkinter import simpledialog, ttk

import serial
from serial.tools.list_ports import comports

from .csi_protocol import LineReader, Sample, parse_sample, router_mac, wifi_channel

RSSI_WINDOW_SECONDS = 30


class Receiver(ttk.Frame):
    """One UART, protocol session, Tk panel and RSSI history per receiver."""

    def __init__(self, parent, port_name):
        super().__init__(parent)
        self.port_name = port_name
        self.port = None
        self.state = "offline"
        self.handshake_timed_out = False
        self.session = ""
        self.target = None
        self.lines = LineReader()
        self.deadline = self.next_request = self.last_sample = 0.0
        self.watch_started = 0.0
        self.sample_count = 0
        self.sample: Sample | None = None
        self.rssi = deque(maxlen=30)
        self.rf_points = deque(maxlen=256)
        self.rf_counts = None
        self.next_rssi_draw = 0.0
        self.mac = tk.StringVar()
        self.channel = tk.StringVar(value="1")
        self.status = tk.StringVar()
        self.strength = tk.StringVar(value="— dBm")
        self.summary = tk.StringVar()
        self.source = tk.StringVar(value="Chưa chọn nguồn thu")
        self.radio = tk.StringVar()
        self._layout()
        self._controls()

    def _layout(self):
        body = ttk.Frame(self, padding=(14, 12, 14, 8))
        body.pack(fill="both", expand=True)
        left = ttk.Frame(body, padding=(0, 0, 16, 0))
        left.pack(side="left", fill="y")
        self.scan_button = ttk.Button(left, text="Quét router thụ động", command=self.scan)
        self.scan_button.pack(fill="x", pady=(0, 6))
        table = ttk.Frame(left)
        table.pack(fill="both", expand=True)
        self.routers = ttk.Treeview(table, columns=("ssid", "bssid", "channel", "rssi"), show="headings",
                                    height=8, selectmode="browse")
        for key, name, width in (("ssid", "Tên Wi-Fi", 100), ("bssid", "BSSID", 142), ("channel", "Kênh", 45),
                                 ("rssi", "dBm", 46)):
            self.routers.heading(key, text=name)
            self.routers.column(key, width=width, stretch=(key == "ssid"))
        scroll = ttk.Scrollbar(table, orient="vertical", command=self.routers.yview)
        self.routers.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        self.routers.pack(side="left", fill="both", expand=True)
        self.routers.bind("<<TreeviewSelect>>", self._choose)
        ttk.Label(left, text="BSSID của router").pack(anchor="w", pady=(12, 2))
        ttk.Entry(left, textvariable=self.mac).pack(fill="x")
        row = ttk.Frame(left)
        row.pack(fill="x", pady=8)
        ttk.Label(row, text="Kênh 2,4 GHz").pack(side="left")
        ttk.Combobox(row, textvariable=self.channel, width=4, state="readonly",
                     values=tuple(range(1, 14))).pack(side="right")
        self.watch_button = ttk.Button(left, text="Bắt đầu thu", command=self.watch)
        self.watch_button.pack(fill="x")

        right = ttk.Frame(body)
        right.pack(side="left", fill="both", expand=True)
        ttk.Label(right, textvariable=self.source, font=("Segoe UI", 11)).pack(anchor="w")
        ttk.Label(right, textvariable=self.radio).pack(anchor="w")
        ttk.Label(right, textvariable=self.strength, font=("Segoe UI", 24, "bold")).pack(anchor="w")
        ttk.Label(right, text=f"RSSI (dBm) · {RSSI_WINDOW_SECONDS} giây gần nhất",
                  font=("Segoe UI", 11, "bold")).pack(anchor="w")
        self.rssi_canvas = tk.Canvas(right, background="#122534", highlightthickness=0, height=128)
        self.rssi_canvas.pack(fill="x", pady=(3, 9))
        self.rssi_canvas.bind("<Configure>", lambda _: self.draw_rssi(monotonic()))
        ttk.Label(right, text="Biên độ CSI |H| · mẫu mới nhất",
                  font=("Segoe UI", 11, "bold")).pack(anchor="w", pady=(0, 5))
        ttk.Label(right, textvariable=self.summary).pack(anchor="w")
        self.canvas = tk.Canvas(right, background="#122534", highlightthickness=0, width=360)
        self.canvas.pack(fill="both", expand=True)
        self.canvas.bind("<Configure>", lambda _: self.draw())
        ttk.Separator(self).pack(fill="x")
        ttk.Label(self, textvariable=self.status, padding=(14, 8),
                  wraplength=860).pack(fill="x")

    def _controls(self):
        available = self.state in {"idle", "live"}
        for button in (self.scan_button, self.watch_button):
            button.state(["!disabled" if available else "disabled"])

    def connect(self):
        try:
            self.port = serial.Serial(port=None, baudrate=115200, timeout=0, write_timeout=0.2)
            # Set both lines before opening so discovery does not request bootloader mode.
            self.port.dtr = False
            self.port.rts = False
            self.port.port = self.port_name
            self.port.open()
            self.port.reset_input_buffer()
        except (OSError, ValueError) as exc:
            self.disconnect(f"Không mở được {self.port_name} ({exc}).")
            return
        self.lines = LineReader()
        self.state = "hello"
        self.deadline = monotonic() + 8
        self.next_request = 0
        self.status.set("Đang chờ ESP32-S3 xác nhận firmware đo CSI…")
        self._controls()

    def disconnect(self, message):
        if self.port is not None:
            try:
                if self.state in {"scan", "starting", "live"}:
                    self.port.write(b"STOP\n")
            except OSError:
                pass
            try:
                self.port.close()
            except OSError:
                pass
            self.port = None
        self.state = "offline"
        self.session = ""
        self.target = None
        self.routers.delete(*self.routers.get_children())
        self.clear_samples()
        self.source.set("Chưa chọn nguồn thu")
        self.status.set(message)
        self._controls()

    def clear_samples(self):
        self.rssi.clear()
        self.rf_points.clear()
        self.rf_counts = None
        self.next_rssi_draw = 0.0
        self.sample = None
        self.last_sample = 0
        self.sample_count = 0
        self.strength.set("— dBm")
        self.summary.set("")
        self.radio.set("")
        self.draw_rssi(monotonic())
        self.draw()

    def send(self, command):
        try:
            self.port.write((command + "\n").encode("ascii"))
        except (OSError, serial.SerialException) as exc:
            self.disconnect(f"Mất kết nối USB-UART ({exc}).")

    def _begin(self, state):
        self.clear_samples()
        self.session = token_hex(4)
        self.state = state
        self.deadline = monotonic() + 8
        self._controls()

    def scan(self):
        self._begin("scan")
        self.target = None
        self.source.set("Chưa chọn nguồn thu")
        self.routers.delete(*self.routers.get_children())
        self.status.set("ESP32-S3 đang nghe beacon trên các kênh 2,4 GHz…")
        self.send(f"SCAN {self.session}")

    def _choose(self, _):
        selection = self.routers.selection()
        if selection:
            self.mac.set(selection[0])
            self.channel.set(self.routers.set(selection[0], "channel"))

    def watch(self):
        try:
            target = router_mac(self.mac.get()), wifi_channel(self.channel.get())
        except ValueError as exc:
            self.status.set(str(exc))
            return
        self._begin("starting")
        self.target = target
        self.source.set("Đang chọn nguồn thu…")
        self.status.set("Đang chờ ESP32-S3 áp dụng BSSID và kênh.")
        self.send(f"WATCH {self.session} {target[0]} {target[1]}")

    def tick(self):
        try:
            if self.port:
                data = self.port.read(min(8192, self.port.in_waiting))
                for line in self.lines.feed(data):
                    try:
                        self.handle(line)
                    except (ValueError, IndexError):
                        continue  # Ignore partial, corrupt or unrelated console output.
                self._advance(monotonic())
        except (OSError, serial.SerialException) as exc:
            self.disconnect(f"Mất kết nối USB-UART ({exc}).")

    def _advance(self, now):
        if self.state in {"offline", "idle"}:
            return
        if now >= self.deadline:
            self.handshake_timed_out = self.state == "hello"
            self.disconnect("ESP32-S3 không phản hồi. Kiểm tra cổng USB-UART và firmware đo CSI.")
            return
        if self.state == "live":
            if now >= self.next_rssi_draw:
                self.draw_rssi(now)
                self.next_rssi_draw = now + 0.5
            if self.rf_points:
                received, value = self.rf_points[-1]
                frame_age = int(now - received)
                strength = f"{value} dBm" if frame_age < 2 else f"{value} dBm · {frame_age} giây trước"
                if self.strength.get() != strength:
                    self.strength.set(strength)
            age = int(now - (self.last_sample or self.watch_started))
            if age >= 2:
                if self.sample is None:
                    message = f"Đã chờ {age} giây · 0 mẫu CSI. RSSI lấy từ các khung Wi-Fi thu được."
                else:
                    message = f"Đã nhận {self.sample_count} mẫu CSI. Mẫu cuối cách đây {age} giây."
                    if not self.rf_points:
                        self.strength.set(f"{self.sample.rssi} dBm · mẫu cuối CSI")
                if self.status.get() != message:
                    self.status.set(message)
        if now >= self.next_request:
            if self.state == "hello":
                self.send("HELLO")
                self.next_request = now + 0.6
            elif self.state == "live":
                self.send(f"READ {self.session}")
                self.next_request = now + 0.15

    def handle(self, line):
        if self.state == "hello" and line == "CSI_MONITOR 1":
            self.state = "idle"
            self.status.set("Đã kết nối. Quét router hoặc nhập BSSID và kênh.")
            self._controls()
            return
        if self.state in {"hello", "legacy"} and "ISAC_RX:" in line:
            metrics = re.search(r"\[Rx\d+\].*?pkt_s=(\d+) pkt_c=(\d+) \| RSSI=(-?\d+)", line)
            if metrics:
                sensing, comm, rssi = map(int, metrics.groups())
                self.state = "legacy"
                self.deadline = monotonic() + 5
                self.source.set("Firmware ISAC_RX · RSSI tổng hợp")
                self.strength.set(f"{rssi} dBm" if sensing + comm else "— dBm")
                self.summary.set(f"{sensing + comm} gói trong chu kỳ vừa qua")
                self.status.set("Nạp firmware đo CSI qua USB để chọn router và xem sóng mang.")
                self.draw()
            return
        fields = line.split()
        if len(fields) < 2 or fields[1] != self.session:
            return
        kind, args = fields[0], fields[2:]
        if kind == "ERR":
            self.clear_samples()
            self.state = "idle"
            self.session = ""
            self.source.set("Chưa chọn nguồn thu")
            self.status.set(f"ESP32-S3 từ chối lệnh ({' '.join(args)}). Kiểm tra kênh và thử lại.")
            self._controls()
        elif self.state == "scan" and kind == "AP" and len(args) == 4:
            mac = router_mac(args[0])
            channel, rssi = wifi_channel(args[1]), int(args[2])
            if not -128 <= rssi <= 0:
                return
            name = "Ẩn SSID" if args[3] == "-" else bytes.fromhex(args[3]).decode("utf-8", "replace")
            name = "".join(c if c.isprintable() else " " for c in name)
            values = (name, mac, channel, rssi)
            if self.routers.exists(mac):
                self.routers.item(mac, values=values)
            else:
                self.routers.insert("", "end", iid=mac, values=values)
        elif self.state == "scan" and kind == "END" and not args:
            self.state = "idle"
            count = len(self.routers.get_children())
            self.status.set(f"Tìm thấy {count} router. Chọn một dòng hoặc nhập BSSID và kênh.")
            self._controls()
        elif self.state == "starting" and kind == "OK" and len(args) == 2:
            if (router_mac(args[0]), wifi_channel(args[1])) == self.target:
                self.state = "live"
                self.watch_started = monotonic()
                self.source.set(f"{self.target[0]}   ·   Kênh {self.target[1]}")
                self.status.set("Đang nghe thụ động để đo RSSI và CSI.")
                self.deadline = monotonic() + 3
                self.next_request = 0
                self._controls()
        elif self.state == "live" and kind == "WAIT" and not args:
            self.deadline = monotonic() + 3
        elif self.state == "live" and kind == "RF" and len(args) == 4:
            mgmt, data, rssi, age_ms = map(int, args)
            if min(mgmt, data, age_ms) >= 0 and -128 <= rssi <= 0:
                self.radio.set(f"Khung từ router: {mgmt} quản lý · {data} dữ liệu")
                counts = (mgmt, data)
                if (mgmt or data) and counts != self.rf_counts:
                    received = monotonic() - age_ms / 1000
                    if self.rf_points:
                        received = max(received, self.rf_points[-1][0])
                    self.rf_points.append((received, rssi))
                    self.rf_counts = counts
                    self.next_rssi_draw = 0.0
        elif self.state == "live" and kind == "CSI" and len(args) == 6:
            if (router_mac(args[0]), wifi_channel(args[1])) != self.target:
                return
            sample = parse_sample(args[2:])
            self.sample = sample
            self.sample_count += 1
            self.last_sample = monotonic()
            self.deadline = self.last_sample + 3
            self.rssi.append(sample.rssi)
            if not self.rf_points:
                self.strength.set(f"{sample.rssi} dBm · CSI")
            self.summary.set(f"RSSI của {len(self.rssi)} mẫu CSI · TB {sum(self.rssi)/len(self.rssi):.1f} dBm"
                             f"   ·   Min {min(self.rssi)}   ·   Max {max(self.rssi)} dBm")
            self.status.set(f"Đang thu thụ động · Đã nhận {self.sample_count} mẫu CSI.")
            self.draw()

    def draw_rssi(self, now):
        canvas = self.rssi_canvas
        canvas.delete("all")
        width, height = canvas.winfo_width(), canvas.winfo_height()
        if width < 100 or height < 75:
            return
        start = now - RSSI_WINDOW_SECONDS
        visible = [(received, value) for received, value in self.rf_points if received >= start]
        if not visible:
            canvas.create_text(width / 2, height / 2, text="Chưa có khung Wi-Fi trong cửa sổ đo", fill="#a9c4d4")
            return
        values = [value for _, value in visible]
        low = math.floor(min(values) / 10) * 10
        high = max(low + 10, math.ceil(max(values) / 10) * 10)
        x0, x1, y0, y1 = 38, width - 28, height - 26, 13
        for value in (low, (low + high) // 2, high):
            y = y0 - (y0 - y1) * (value - low) / (high - low)
            canvas.create_line(x0, y, x1, y, fill="#355061")
            canvas.create_text(x0 - 6, y, anchor="e", text=str(value), fill="#bcd4dc")
        for offset in (-RSSI_WINDOW_SECONDS, -20, -10, 0):
            x = x1 + (x1 - x0) * offset / RSSI_WINDOW_SECONDS
            canvas.create_line(x, y1, x, y0, fill="#355061")
            canvas.create_text(x, y0 + 12, text=f"{offset} s", fill="#bcd4dc")
        previous = None
        for received, value in visible:
            x = x0 + (x1 - x0) * (received - start) / RSSI_WINDOW_SECONDS
            y = y0 - (y0 - y1) * (value - low) / (high - low)
            if previous and received - previous[0] < 2:
                canvas.create_line(previous[1], previous[2], x, y, fill="#52d9bf", width=2, tags="rssi")
            else:
                canvas.create_oval(x - 2, y - 2, x + 2, y + 2, fill="#52d9bf", outline="", tags="rssi")
            previous = received, x, y

    def draw(self):
        c = self.canvas
        c.delete("all")
        w, h = c.winfo_width(), c.winfo_height()
        if not self.sample:
            message = "Firmware hiện tại chỉ gửi RSSI" if self.state == "legacy" else "Đang chờ mẫu CSI"
            c.create_text(w/2, h/2, text=message, fill="#a9c4d4")
            return
        if w < 100 or h < 80:
            return
        values = self.sample.amplitudes
        top = max(4, 4 * math.ceil(float(max(values)) / 4))
        x0, x1, y0, y1 = 38, w-22, h-42, 17
        for j in range(5):
            y = y0 - (y0-y1)*j/4
            c.create_line(x0, y, x1, y, fill="#355061")
            c.create_text(x0-6, y, anchor="e", text=str(top*j//4), fill="#bcd4dc")
        for k in (0, 16, 32, 48, 63):
            x = x0 + (x1-x0)*k/63
            c.create_text(x, y0+11, text=str(k), fill="#bcd4dc")
        c.create_text((x0+x1)/2, h-10, text="Chỉ số bin LLTF trong bộ đệm", fill="#bcd4dc")
        points = [(x0+(x1-x0)*k/63, y0-(y0-y1)*float(v)/top)
                  for k, v in enumerate(values, start=self.sample.first_bin)]
        if len(points) > 1:
            c.create_line(*points, fill="#52d9bf", width=2)
        else:
            x, y = points[0]
            c.create_oval(x-2, y-2, x+2, y+2, fill="#52d9bf")

class Monitor:
    # Espressif, WCH CH34x/CH91xx, CP210x and FTDI USB serial bridges.
    USB_VENDORS = {0x303A, 0x1A86, 0x10C4, 0x0403}

    def __init__(self, root: tk.Tk):
        self.root = root
        root.title("Quan sát CSI Wi-Fi · ESP32")
        root.minsize(900, 500)
        root.geometry("1060x620")
        self.receivers: dict[str, Receiver] = {}
        self.slots: dict[str, int] = {}
        self.manual_ports = set()
        self.failures = {}
        self.next_scan = 0
        self.discovery_notice = ""
        self.count = tk.StringVar(value="0 Rx")
        self.notice = tk.StringVar()
        header = ttk.Frame(root, padding=(16, 10))
        header.pack(fill="x")
        ttk.Label(header, text="Quan sát CSI Wi-Fi", font=("Segoe UI", 17, "bold")).pack(side="left")
        ttk.Label(header, textvariable=self.count, padding=(14, 0)).pack(side="left")
        ttk.Button(header, text="Chọn cổng…", command=self.choose_port).pack(side="right")
        self.tabs = ttk.Notebook(root)
        self.tabs.pack(fill="both", expand=True, padx=10)
        ttk.Label(root, textvariable=self.notice, wraplength=880, padding=(14, 5)).pack(fill="x")
        self.timer = root.after(0, self.tick)
        root.protocol("WM_DELETE_WINDOW", self.close)

    def choose_port(self):
        name = simpledialog.askstring("USB-UART", "Tên cổng của ESP32 (ví dụ COM18)", parent=self.root)
        if name and name.strip():
            name = name.strip()
            if re.fullmatch(r"com\d+", name, re.IGNORECASE):
                name = name.upper()
            self.manual_ports.add(name)
            self.failures.pop(name, None)
            self.next_scan = 0

    def _remove(self, name):
        rx = self.receivers.pop(name)
        if name in self.slots:
            self.tabs.forget(rx)
            del self.slots[name]
        rx.disconnect("Đã ngắt USB.")
        rx.destroy()

    def discover(self, now):
        try:
            devices = sorted(comports())
        except OSError as exc:
            return f"Không đọc được danh sách cổng USB ({exc})."
        names = {p.device for p in devices}
        for name in self.receivers.keys() - names:
            self._remove(name)
        for name in self.failures.keys() - names:
            del self.failures[name]
        for device in devices:
            name = device.device
            if name in self.receivers or (device.vid not in self.USB_VENDORS and name not in self.manual_ports):
                continue
            if name in self.failures and now < self.failures[name][0]:
                continue
            self.failures.pop(name, None)
            rx = Receiver(self.tabs, name)
            self.receivers[name] = rx
            rx.connect()
        absent = sorted(self.manual_ports - names)
        return f"Chưa thấy cổng {', '.join(absent)}." if absent else ""

    def tick(self):
        now = monotonic()
        if now >= self.next_scan:
            self.discovery_notice = self.discover(now)
            self.next_scan = now + 1
        for name, rx in list(self.receivers.items()):
            rx.tick()
            if rx.state == "offline":
                # Busy ports or lost devices can recover. Reprobe an unrelated UART
                # only on replug or explicit port selection after a failed handshake.
                retry = float("inf") if rx.handshake_timed_out else now + 4
                self.failures[name] = (retry, rx.status.get())
                self._remove(name)
            elif rx.state != "hello" and name not in self.slots:
                slot = 1
                while slot in self.slots.values():
                    slot += 1
                self.slots[name] = slot
                self.tabs.add(rx, text=f"Rx {slot} · {name}")
            if name in self.slots:
                label = f"Rx {self.slots[name]} · {name}"
                if rx.rf_points:
                    received, value = rx.rf_points[-1]
                    if now - received < 2:
                        label += f" · {value} dBm"
                elif rx.sample is not None and now - rx.last_sample < 2:
                    label += f" · {rx.sample.rssi} dBm"
                if self.tabs.tab(rx, "text") != label:
                    self.tabs.tab(rx, text=label)
        self.count.set(f"{len(self.slots)} Rx")
        notices = [self.discovery_notice] if self.discovery_notice else []
        notices.extend(f"{name} · {reason}" for name, (_, reason) in self.failures.items())
        pending = self.receivers.keys() - self.slots.keys()
        if pending:
            notices.append("Đang nhận diện " + ", ".join(sorted(pending)) + "…")
        if not notices and not self.slots:
            notices.append("Đang chờ ESP32 qua USB-UART. Cắm bo để bắt đầu.")
        self.notice.set("   ".join(notices))
        self.timer = self.root.after(50, self.tick)

    def close(self):
        self.root.after_cancel(self.timer)
        for name in list(self.receivers):
            self._remove(name)
        self.root.destroy()


def main():
    root = tk.Tk()
    Monitor(root)
    root.mainloop()


if __name__ == "__main__":
    main()
