"""scripts/viewer_server.py solo deja abrir el WebSocket del visor a su propia página."""

import base64
import importlib.util
import json
import socket
import subprocess
import sys
import time
from pathlib import Path

import pytest

pytest.importorskip("ocp_viewer")
websockets_sync = pytest.importorskip("websockets.sync.client")

ROOT = Path(__file__).resolve().parents[1]
SERVER = ROOT / "scripts" / "viewer_server.py"


def load_server():
    spec = importlib.util.spec_from_file_location("lc_viewer_server", SERVER)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


@pytest.fixture
def viewer(tmp_path):
    """El servidor real en un puerto libre; para en cuanto acaba el test."""
    port = free_port()
    process = subprocess.Popen(
        [sys.executable, str(SERVER), "--host", "127.0.0.1", "--port", str(port)],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        cwd=tmp_path,
    )
    try:
        deadline = time.monotonic() + 30
        while time.monotonic() < deadline:
            with socket.socket() as sock:
                sock.settimeout(0.3)
                if sock.connect_ex(("127.0.0.1", port)) == 0:
                    break
            time.sleep(0.2)
        else:
            pytest.fail("el visor no ha abierto el puerto")
        yield port
    finally:
        process.terminate()
        process.wait(timeout=10)


def screenshot_message(target: Path) -> str:
    """El mensaje con el que ocp_viewer escribe un fichero en la ruta que le den."""
    data = "data:image/png;base64," + base64.b64encode(b"written by a client").decode()
    text = {"data": data, "filename": str(target)}
    return "U " + json.dumps({"command": "screenshot", "text": text})


def test_allowed_origins_are_the_own_page_and_clients_without_origin():
    origins = load_server().allowed_origins(3939)
    assert origins == ["http://127.0.0.1:3939", "http://localhost:3939", None]


def test_parse_endpoint_ignores_viewer_options():
    server = load_server()
    assert server.parse_endpoint(["--host", "localhost", "--port", "4000", "--debug"]) == (
        "localhost",
        4000,
    )
    assert server.parse_endpoint([]) == ("127.0.0.1", 3939)


def test_refuses_to_listen_outside_localhost():
    done = subprocess.run(
        [sys.executable, str(SERVER), "--host", "0.0.0.0", "--port", str(free_port())],
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert done.returncode != 0
    assert "localhost" in done.stderr


def test_rejects_websocket_from_another_origin(viewer, tmp_path):
    target = tmp_path / "pwned.txt"
    with pytest.raises(Exception) as rejected:  # noqa: B017  websockets: InvalidStatus 403
        with websockets_sync.connect(
            f"ws://127.0.0.1:{viewer}/", additional_headers={"Origin": "https://evil.example"}
        ) as ws:
            ws.send(screenshot_message(target))
            time.sleep(1)
    assert "403" in str(rejected.value)
    assert not target.exists()


def test_accepts_the_own_page_and_python_clients(viewer):
    for headers in ({"Origin": f"http://127.0.0.1:{viewer}"}, {}):
        with websockets_sync.connect(f"ws://127.0.0.1:{viewer}/", additional_headers=headers) as ws:
            ws.send("C " + json.dumps("status"))
            assert json.loads(ws.recv(timeout=10))["command"] == "status"
