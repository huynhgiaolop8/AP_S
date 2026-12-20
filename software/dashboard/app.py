"""Run with python -m software.dashboard.app [--simulate | --manual | --rs485 COM3]."""

import argparse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import socket

import yaml

from .web_model import Dashboard


ROOT = Path(__file__).resolve().parent
ASSETS = {
    "/": ("index.html", "text/html"),
    "/dashboard.css": ("dashboard.css", "text/css"),
    "/dashboard.js": ("dashboard.js", "text/javascript"),
    "/charts.js": ("charts.js", "text/javascript"),
}


class LocalServer(ThreadingHTTPServer):
    """A single owner for the TCP port and for each physical device."""

    allow_reuse_address = False
    allow_reuse_port = False

    def __init__(self, port, dashboard):
        self.dashboard = dashboard
        self.assets = {
            path: ((ROOT / "static" / name).read_bytes(), media)
            for path, (name, media) in ASSETS.items()
        }
        super().__init__(("127.0.0.1", port), DashboardHandler)
        self.hosts = {f"127.0.0.1:{self.server_port}", f"localhost:{self.server_port}"}

    def server_bind(self):
        if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()

    def get_request(self):
        client, address = super().get_request()
        client.settimeout(5)
        return client, address


class DashboardHandler(BaseHTTPRequestHandler):
    def log_request(self, code="-", size="-"):
        if int(code) >= 400:
            super().log_request(code, size)

    def reply(self, code, payload, content_type="application/json"):
        if not isinstance(payload, bytes):
            payload = json.dumps(payload, ensure_ascii=False, allow_nan=False,
                                 separators=(",", ":")).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", content_type + "; charset=utf-8")
        self.send_header("Content-Length", str(len(payload)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy", "default-src 'self'; frame-ancestors 'none'; "
                         "object-src 'none'; base-uri 'none'; form-action 'self'")
        self.end_headers()
        try:
            self.wfile.write(payload)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def allowed(self):
        host = self.headers.get("Host")
        origin = self.headers.get("Origin")
        if host not in self.server.hosts or (origin is not None and origin != f"http://{host}"):
            self.reply(403, {"error": "Chỉ chấp nhận yêu cầu từ giao diện cục bộ."})
            return False
        return True

    def do_GET(self):
        if not self.allowed():
            return
        if self.path in self.server.assets:
            self.reply(200, *self.server.assets[self.path])
        elif self.path == "/favicon.ico":
            self.reply(204, b"", "image/x-icon")
        elif self.path in {"/api/state", "/api/status"}:
            self.reply(200, self.server.dashboard.snapshot(operation=self.path == "/api/status"))
        else:
            self.reply(404, {"error": "Đường dẫn không tồn tại."})

    def do_POST(self):
        if not self.allowed():
            return
        if self.path != "/api/command":
            self.reply(404, {"error": "Đường dẫn không tồn tại."})
            return
        if self.headers.get_content_type() != "application/json" or self.headers.get("Transfer-Encoding"):
            self.reply(415, {"error": "Cần nội dung JSON."})
            return
        try:
            size = int(self.headers.get("Content-Length", "0"))
            if not 0 < size <= 2048:
                self.reply(413, {"error": "Kích thước lệnh không hợp lệ."})
                return
            raw = self.rfile.read(size)
            if len(raw) != size:
                raise ValueError("Thiếu nội dung")
            command = json.loads(raw.decode("utf-8"))
        except (ValueError, RecursionError, TimeoutError):
            self.reply(400, {"error": "Lệnh JSON không hợp lệ."})
            return
        try:
            self.server.dashboard.command(command)
        except ValueError as exc:
            self.reply(400, {"error": str(exc)})
            return
        self.reply(202, {"ok": True})


def create_dashboard(*, simulate=False, manual=False, rs485=None):
    config = yaml.safe_load((ROOT.parent / "config/system_config.yaml").read_text(encoding="utf-8"))
    transport = "simulate" if simulate else "rs485" if rs485 else "usb"
    dashboard = Dashboard(config, transport)
    if simulate:
        from .web_demo import DemoHub
        dashboard.hub = DemoHub(dashboard.event)
    elif rs485:
        from .web_serial import RS485Hub
        settings = config["transport"]
        dashboard.hub = RS485Hub(dashboard.event, port=rs485, baudrate=settings["baudrate"],
                                 poll_interval_ms=settings["poll_interval_ms"],
                                 reply_timeout_ms=settings["reply_timeout_ms"])
    else:
        from .web_serial import SerialHub
        dashboard.hub = SerialHub(dashboard.event, auto_connect=not manual)
    return dashboard


def main():
    parser = argparse.ArgumentParser(description="ISAC · Giám sát ESP32 trên 127.0.0.1")
    parser.add_argument("--port", type=int, default=8765, help="Cổng HTTP (mặc định 8765)")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--simulate", action="store_true", help="Mô phỏng 4 Rx, không mở COM")
    group.add_argument("--manual", action="store_true", help="Chỉ mở cổng USB được chọn trong GUI")
    group.add_argument("--rs485", metavar="COM", help="Hỏi gói trạng thái qua một cổng USB-RS485")
    args = parser.parse_args()
    if not 0 <= args.port <= 65535:
        parser.error("Cổng HTTP ngoài phạm vi.")
    dashboard = create_dashboard(simulate=args.simulate, manual=args.manual, rs485=args.rs485)
    try:
        server = LocalServer(args.port, dashboard)
    except OSError as exc:
        parser.error(f"Không thể mở 127.0.0.1:{args.port}. Dùng --port để chọn cổng khác. {exc}")
    with server:
        try:
            dashboard.hub.start()
            print(f"ISAC | http://127.0.0.1:{server.server_port}/ | {dashboard.transport} | Ctrl+C",
                  flush=True)
            server.serve_forever()
        except KeyboardInterrupt:
            pass
        finally:
            dashboard.hub.close()


if __name__ == "__main__":
    main()
