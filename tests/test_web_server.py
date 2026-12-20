"""Exercise the actual loopback socket using only in-memory receivers."""

from concurrent.futures import ThreadPoolExecutor
from http.client import HTTPConnection
import json
from threading import Thread

import pytest

from software.dashboard.app import LocalServer, create_dashboard


@pytest.fixture
def server():
    dashboard = create_dashboard(simulate=True)
    with LocalServer(0, dashboard) as server:
        dashboard.hub.start()
        worker = Thread(target=server.serve_forever, args=(0.02,))
        worker.start()
        try:
            yield server
        finally:
            server.shutdown()
            worker.join(timeout=3)
            dashboard.hub.close()
            assert not worker.is_alive()


def fetch(server, path="/api/state", payload=None, **headers):
    connection = HTTPConnection(*server.server_address, timeout=3)
    try:
        body = None
        if payload is not None:
            body = json.dumps(payload)
            headers.setdefault("Content-Type", "application/json")
        connection.request("POST" if body else "GET", path, body=body, headers=headers)
        response = connection.getresponse()
        data = response.read()
        if response.getheader("Content-Type").startswith("application/json"):
            data = json.loads(data)
        return response.status, data
    finally:
        connection.close()


def test_loopback_exclusive_bind_local_assets_and_origin(server):
    assert server.server_address[0] == "127.0.0.1"
    with pytest.raises(OSError):
        with LocalServer(server.server_port, server.dashboard):
            pytest.fail("Two owners of the same port")
    for path in ("/", "/dashboard.js", "/charts.js", "/dashboard.css"):
        code, content = fetch(server, path)
        assert code == 200 and content
    assert fetch(server, "/../../software/config/system_config.yaml")[0] == 404
    assert fetch(server, Host="other.invalid")[0] == 403
    assert fetch(server, Host=f"localhost:{server.server_port}")[0] == 200
    stop = {"rx": 1, "action": "stop"}
    assert fetch(server, "/api/command", stop, Origin="https://other.invalid")[0] == 403
    assert fetch(server, "/api/command", stop, **{"Content-Type": "text/plain"})[0] == 415
    assert fetch(server, "/api/command", {"action": "x" * 3000})[0] == 413
    assert fetch(server)[1]["receivers"][0]["state"] == "live"


def test_multiple_clients_share_acquisition_and_reject_invalid_controls(server):
    def control(**values):
        return fetch(server, "/api/command", values, Origin=f"http://127.0.0.1:{server.server_port}")[0]

    with ThreadPoolExecutor(max_workers=4) as clients:
        results = list(clients.map(lambda _: fetch(server), range(8)))
    assert all(code == 200 and len(data["receivers"]) == 4 for code, data in results)
    assert control(rx=True, action="scan") == 400
    assert control(rx=5, action="scan") == 400
    assert control(rx=1, action="watch", mac="not a mac", channel=1) == 400
    assert control(rx=1, action="watch", mac="02:00:00:11:22:33", channel=14) == 400
    assert control(rx=1, action="threshold", value=float("nan")) == 400
    assert control(rx=1, action="calibrate") == 202
    assert control(rx=1, action="threshold", value=0.18) == 202
    node = fetch(server)[1]["receivers"][0]
    assert node["detector"]["threshold"] == 0.18
    assert node["detector"]["state"] == "calibrating"
    assert control(rx=1, action="stop") == 202
    assert control(rx=1, action="calibrate") == 400
    rows = fetch(server)[1]["receivers"]
    assert rows[0]["state"] == "idle" and rows[0]["history"] == []
    assert all(row["state"] == "live" for row in rows[1:])
    assert control(rx=1, action="scan") == 202
    assert control(rx=1, action="watch", mac="02:00:00:00:02:06", channel=6) == 202
    assert fetch(server)[1]["receivers"][0]["channel"] == 6
    status = fetch(server, "/api/status")[1]
    assert all("compact" in row and "bins" not in row and "history" not in row for row in status["receivers"])
    assert control(rx=2, action="disconnect") == 202
    assert control(rx=2, action="connect", port="USB-1") == 400
    assert control(rx=2, action="connect", port="USB-2") == 202
