"""Local dashboard acquisition tests. Fake enumerators and ports only."""

from threading import Event

import pytest
from serial.tools.list_ports_common import ListPortInfo

from software.dashboard import web_serial as web
from software.gateway.rs485_protocol import compute_xor_checksum, parse_data_frame


class FakePort:
    def __init__(self, **kwargs):
        self.is_open = False
        self.writes = []
        self.input = bytearray()

    def open(self):
        assert not self.rts and not self.dtr
        self.is_open = True

    def reset_input_buffer(self):
        self.input.clear()

    def close(self):
        self.is_open = False

    @property
    def in_waiting(self):
        return len(self.input)

    def read(self, size):
        chunk = bytes(self.input[:size])
        del self.input[:size]
        return chunk

    def write(self, frame):
        self.writes.append(frame.decode("ascii").strip())
        return len(frame)


def device(name, serial_number=None, vid=0x1A86):
    port = ListPortInfo(name)
    port.vid, port.pid = vid, 0x55D3
    port.serial_number = serial_number
    return port


@pytest.fixture
def usb(monkeypatch):
    devices, events = [], []
    monkeypatch.setattr(web, "comports", lambda: devices)
    monkeypatch.setattr(web.serial, "Serial", FakePort)
    hub = web.SerialHub(lambda rx, kind, **params: events.append((rx, kind, params)))
    return hub, devices, events


def test_monitor_scan_watch_stale_frames_and_stop(usb):
    hub, devices, events = usb
    devices.append(device("COM18"))
    hub._discover(0)
    hub._tick()
    port = hub._links[1].port
    assert port.writes == ["HELLO"]
    port.input.extend(b"boot log\r\nCSI_MONITOR 1\r\n")
    hub._tick()
    hub.command(1, "scan")
    hub._tick()
    op, scan = port.writes[-1].split()
    assert op == "SCAN"
    mac = "02:11:22:33:44:55"
    port.input.extend(f"AP {scan} {mac} 6 -42 4150\nEND {scan}\n".encode())
    hub._tick()
    assert events[-2] == (1, "ap", dict(mac=mac, ssid="AP", channel=6, rssi=-42))
    hub.command(1, "watch", mac=mac, channel=6)
    hub._tick()
    sid = port.writes[-1].split()[1]
    assert port.writes[-1] == f"WATCH {sid} {mac} 6"
    port.input.extend(f"OK {scan} {mac} 6\nOK {sid} {mac} 7\nOK {sid} {mac} 6\n".encode())
    hub._tick()
    assert events[-1] == (1, "watch", dict(mac=mac, channel=6))
    assert port.writes[-1] == f"READ {sid}"
    events.clear()
    port.input.extend((
        f"RF {sid} 3 0 -44 15\nWAIT {sid}\nRF {sid} 3 0 -44 165\n"
        f"CSI {scan} {mac} 6 -41 0 4 fffe0102\nCSI {sid} {mac} 7 -40 0 4 fffe0102\n"
        f"CSI {sid} {mac} 6 -41 0 4 ffff\nCSI {sid} {mac} 6 -41 0 4 0304"
    ).encode())
    hub._tick()
    assert events == [(1, "rf", dict(mgmt=3, data=0, rssi=-44, age_ms=15))]
    port.input.extend(b"0403\n")
    hub._tick()
    assert events[-1][1] == "csi" and list(events[-1][2]["sample"].amplitudes) == [5, 5]
    hub.command(1, "stop")
    hub._tick()
    assert "STOP" in port.writes and hub._links[1].state == "idle"


def test_hotplug_sticky_assignment_manual_remap_and_unknown_ports(usb):
    hub, devices, _ = usb
    devices.extend([device("COM2", vid=0xDEAD), device("COM5", "chip-a"),
                    device("COM6"), device("COM7"), device("COM8")])
    hub._discover(0)
    hub._tick()
    assert {i: rx.name for i, rx in hub._links.items()} == {
        1: "COM5", 2: "COM6", 3: "COM7", 4: "COM8",
    }
    previous = hub._links[1].port
    devices.pop(1)
    hub._discover(1)
    hub._tick()
    assert not previous.is_open and 1 not in hub._links
    devices.append(device("COM10", "chip-a"))
    hub._discover(2)
    hub._tick()
    assert hub._links[1].name == "COM10"
    hub.command(1, "disconnect")
    hub._tick()
    hub._discover(3)
    assert 1 not in hub._links
    for port in ("COM6", "COM12", "/etc/passwd"):
        with pytest.raises(ValueError):
            hub.command(1, "connect", port=port)
    hub.command(1, "connect", port="COM2")
    hub._tick()
    assert hub._links[1].name == "COM2"


def test_manual_mode_compact_and_legacy(usb):
    hub, devices, events = usb
    hub._auto_connect = False
    devices.extend([device("COM5"), device("COM6")])
    hub._discover(0)
    assert not hub._links
    hub.command(1, "connect", port="COM5")
    hub.command(2, "connect", port="COM6")
    hub._tick()
    payload = 'DATA,{"rx_id":1,"occupied":1}'
    hub._links[1].port.input.extend(f"${payload}*{compute_xor_checksum(payload)}\n".encode())
    hub._links[2].port.input.extend(
        b"I (123) ISAC_RX: [Rx2] OCC=0 score=0.01 | pkt_s=3 pkt_c=7 | RSSI=-55 SNR=24.0dB PRR=90%\n"
    )
    hub._tick()
    packets = [data["packet"] for _, kind, data in events if kind == "telemetry"]
    assert len(packets) == 2 and packets[0].occupied and packets[1].prr == 0.9
    with pytest.raises(ValueError):
        hub.command(1, "scan")
    hub._links[2].port.input.extend(f"${payload}*{compute_xor_checksum(payload)}\n".encode())
    hub._tick()
    assert events[-1][2]["state"] == "offline"


def test_duplicate_usb_serial_keeps_other_receivers_running(usb):
    hub, devices, _ = usb
    devices.append(device("COM7", "duplicate"))
    hub._discover(0)
    hub._tick()
    first = hub._links[1].port
    devices.append(device("COM4", "duplicate"))
    hub._discover(1)
    hub._tick()
    second = hub._links[2].port
    assert hub._links[1].port is first and second.port == "COM4"
    devices.pop(0)
    hub._discover(2)
    hub._tick()
    assert hub._links[2].port is second and second.is_open and not first.is_open


def test_rs485_worker_uses_single_poller(monkeypatch):
    packet_ready = Event()
    closed = Event()
    packet = 'DATA,{"rx_id":3,"occupied":1}'
    reply = parse_data_frame(f"${packet}*{compute_xor_checksum(packet)}")

    class Bus:
        def __init__(self, port, baudrate, reply_timeout_ms):
            assert port == "COM9"

        def open(self):
            pass

        def poll_node(self, rx):
            return reply if rx == 3 else None

        def close(self):
            closed.set()

    def on_event(rx, kind, **kwargs):
        if kind == "telemetry" and rx == 3 and kwargs["packet"].occupied:
            packet_ready.set()

    monkeypatch.setattr(web, "RS485MasterPoller", Bus)
    hub = web.RS485Hub(on_event, port="COM9")
    hub.start()
    try:
        assert packet_ready.wait(2)
    finally:
        hub.close()
    assert closed.is_set()
