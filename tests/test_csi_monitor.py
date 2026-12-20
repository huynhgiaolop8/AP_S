"""CSI wire format, invalid hardware words and router changes on an open UART."""

import numpy as np
import pytest

from software.dashboard.csi_protocol import LineReader, parse_sample, router_mac
from software.sensing.csi_processor import parse_esp32_csi_iq


def test_line_reader_recovers_at_newline():
    lines = LineReader()
    assert list(lines.feed(b"boot\r\nCS")) == ["boot"]
    assert list(lines.feed(b"I one\n" + b"x" * 513)) == ["CSI one"]
    assert list(lines.feed(b"CSI false\n\xff\nWAIT two\r\n")) == ["WAIT two"]


def test_invalid_hardware_word_preserves_bin_positions():
    sample = parse_sample(["-57", "1", "8", "aaaaaaaafd040080"])
    assert sample.first_bin == 2
    np.testing.assert_allclose(sample.amplitudes, [5, 128])
    assert not parse_esp32_csi_iq([1, 2, 3, 4], first_word_invalid=True).size
    for fields in (["-71", "1", "4", "01020304"], ["-71", "0", "8", "0102"],
                   ["-71", "0", "3", "010203"], ["-71", "0", "2", "00XX"]):
        with pytest.raises(ValueError):
            parse_sample(fields)


def test_bssid_validation():
    assert router_mac("02-AA-00-00-12-34") == "02:aa:00:00:12:34"
    for addr in ("00:00:00:00:00:00", "01:00:00:00:00:01", "abcd"):
        with pytest.raises(ValueError):
            router_mac(addr)


@pytest.fixture
def usb_monitor(monkeypatch):
    tk = pytest.importorskip("tkinter")
    from software.dashboard import csi_monitor as gui
    from serial.tools.list_ports_common import ListPortInfo

    devices = {}
    ports = {}

    def plug(name, vid=0x1a86):
        device = ListPortInfo(name)
        device.vid = vid
        devices[name] = device

    class SerialPort:
        def __init__(self, **kwargs):
            self.buffer = bytearray()
            self.writes = []
            self.unplugged = False
            self.closed = False

        def open(self):
            ports[self.port] = self

        @property
        def in_waiting(self):
            if self.unplugged:
                raise OSError("USB unplugged")
            return len(self.buffer)

        def reset_input_buffer(self):
            self.buffer.clear()

        def read(self, n):
            data = bytes(self.buffer[:n])
            del self.buffer[:n]
            return data

        def write(self, command):
            self.writes.append(command.decode().strip())
            return len(command)

        def close(self):
            self.closed = True

    try:
        root = tk.Tk()
    except tk.TclError as exc:
        pytest.skip(f"Tk display unavailable: {exc}")
    root.attributes("-alpha", 0)
    monkeypatch.setattr(gui, "comports", lambda: list(devices.values()))
    monkeypatch.setattr(gui.serial, "Serial", SerialPort)
    app = gui.Monitor(root)
    root.update()

    def tick():
        root.after_cancel(app.timer)
        app.next_scan = 0
        app.tick()

    try:
        yield app, root, plug, devices, ports, tick
    finally:
        app.close()


def test_tk_capture_switch_and_disconnect(usb_monitor):
    window, root, plug, _, ports, poll = usb_monitor
    plug("COM18")
    poll()
    app = window.receivers["COM18"]
    port = ports["COM18"]

    def tick(data=""):
        port.buffer.extend(data.encode())
        poll()

    a, b = "02:00:00:00:00:01", "02:00:00:00:00:02"
    assert port.writes[-1] == "HELLO"
    tick("CSI_MONITOR 1\n")
    root.update()
    app.scan_button.invoke()
    sid = app.session
    assert port.writes[-1] == f"SCAN {sid}"
    tick(f"AP {sid} {a} 6 -45 4150\nAP {sid} {b} 11 -75 4150\nEND {sid}\n")
    assert app.routers.get_children() == (a, b)
    app.routers.selection_set(a)
    app._choose(None)
    app.watch_button.invoke()
    sid = app.session
    assert port.writes[-1] == f"WATCH {sid} {a} 6"
    tick(f"OK {sid} {a} 6\n")
    assert port.writes[-1] == f"READ {sid}"
    app.watch_started -= 5
    tick(f"RF {sid} 23 4 -45 140\nWAIT {sid}\n")
    assert "0 mẫu CSI" in app.status.get()
    assert "23 quản lý · 4 dữ liệu" in app.radio.get() and app.sample is None
    assert not app.rssi and app.strength.get() == "-45 dBm"
    assert len(app.rf_points) == 1 and app.rssi_canvas.find_withtag("rssi")
    tick(f"RF {sid} 23 4 -45 300\nWAIT {sid}\n")
    assert len(app.rf_points) == 1
    tick(f"CSI {sid} {a} 6 -52 0 4 fd")
    assert app.sample is None
    tick("040308\n")
    assert app.strength.get() == "-45 dBm"
    assert app.sample.amplitudes[0] == 5
    assert any(app.canvas.type(item) == "line" and float(app.canvas.itemcget(item, "width")) == 2
               for item in app.canvas.find_all())
    app.routers.selection_set(b)
    app._choose(None)
    app.watch_button.invoke()
    new = app.session
    assert port.writes[-1] == f"WATCH {new} {b} 11"
    tick(f"CSI {sid} {a} 6 -42 0 4 01020304\nOK {new} {b} 11\n")
    tick(f"CSI {new} {a} 11 -42 0 4 01020304\nCSI {new} {b} 6 -42 0 4 01020304\n")
    tick(f"RF {sid} 24 4 -40 1\n")
    assert app.sample is None and not app.rssi and app.sample_count == 0 and not app.rf_points
    tick(f"CSI {new} {b} 11 -70 0 4 01020304\n")
    assert list(app.rssi) == [-70]
    app.last_sample -= 5
    tick(f"WAIT {new}\n")
    assert app.sample.rssi == -70 and app.sample_count == 1
    assert "mẫu cuối" in app.strength.get() and "5 giây" in app.status.get()
    tick(f"CSI {new} {b} 11 -67 0 4 01020304\n")
    assert app.sample_count == 2 and app.strength.get() == "-67 dBm · CSI"
    port.unplugged = True
    tick()
    assert port.closed and app.port is None
    assert window.count.get() == "0 Rx"


def test_usb_hotplug_four_receivers(usb_monitor):
    app, _, plug, devices, ports, tick = usb_monitor
    plug("COM2", vid=0x9999)
    plug("COM18")
    tick()
    assert set(ports) == {"COM18"} and not app.tabs.tabs()
    ports["COM18"].buffer.extend(b"CSI_MONITOR 1\n")
    tick()
    assert app.count.get() == "1 Rx"
    for n in range(19, 22):
        plug(f"COM{n}")
    tick()
    for n in range(19, 22):
        ports[f"COM{n}"].buffer.extend(b"CSI_MONITOR 1\n")
    tick()
    assert len(app.tabs.tabs()) == 4
    expected = {}
    for i, (name, rx) in enumerate(app.receivers.items()):
        rx.mac.set("02:00:00:00:00:01")
        rx.watch_button.invoke()
        sid = rx.session
        expected[name] = -40-i
        ports[name].buffer.extend((f"OK {sid} 02:00:00:00:00:01 1\n"
                                   f"CSI {sid} 02:00:00:00:00:01 1 {-40-i} 0 2 0304\n").encode())
    tick()
    assert {name: rx.sample.rssi for name, rx in app.receivers.items()} == expected
    remaining_slots = dict(app.slots)
    del remaining_slots["COM18"]
    old_port = ports["COM18"]
    del devices["COM18"]
    tick()
    assert app.slots == remaining_slots and app.count.get() == "3 Rx"
    assert old_port.closed and all(rx.state == "live" for rx in app.receivers.values())
    plug("COM18")
    tick()
    assert ports["COM18"] is not old_port
    ports["COM18"].buffer.extend(b"CSI_MONITOR 1\n")
    tick()
    assert app.count.get() == "4 Rx" and app.receivers["COM18"].sample is None
