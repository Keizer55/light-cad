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


@pytest.fixture(scope="module")
def viewer(tmp_path_factory):
    """El servidor real en un puerto libre; para en cuanto acaba el módulo."""
    port = free_port()
    process = subprocess.Popen(
        [sys.executable, str(SERVER), "--host", "127.0.0.1", "--port", str(port)],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        cwd=tmp_path_factory.mktemp("viewer"),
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


def test_guard_splash_page_adds_model_guard():
    server = load_server()
    raw = '<html><head></head><body onload="showViewer()"></body></html>'
    guarded = server.guard_splash_page(raw)
    assert 'onload="window.__ocpModelShown || showViewer()"' in guarded
    assert "__ocpModelShown = true" in guarded
    assert guarded.count("onload=") == 1


@pytest.mark.slow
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


@pytest.mark.slow
def test_accepts_the_own_page_and_python_clients(viewer):
    for headers in ({"Origin": f"http://127.0.0.1:{viewer}"}, {}):
        with websockets_sync.connect(f"ws://127.0.0.1:{viewer}/", additional_headers=headers) as ws:
            ws.send("C " + json.dumps("status"))
            assert json.loads(ws.recv(timeout=10))["command"] == "status"


@pytest.mark.slow
def test_page_does_not_draw_the_splash_over_a_model(viewer):
    """La página del visor se sirve con la guarda: el logo de `onload` espera al modelo."""
    import urllib.request

    with urllib.request.urlopen(f"http://127.0.0.1:{viewer}/viewer", timeout=10) as response:
        length = int(response.headers["Content-Length"])
        html = response.read().decode("utf-8")
    assert len(html.encode("utf-8")) == length
    assert 'onload="window.__ocpModelShown || showViewer()"' in html
    assert "__ocpModelShown = true" in html
    assert html.count("onload=") == 1


@pytest.mark.slow
def test_a_page_that_registers_late_receives_the_last_model(viewer):
    """La pieza se guarda: una pestaña que se abre o se reconecta después también la recibe."""
    pytest.importorskip("build123d")
    from build123d import Box
    from ocp_viewer import show

    show(Box(10, 10, 10), port=viewer, progress="")  # aún no hay ninguna página abierta

    with websockets_sync.connect(
        f"ws://127.0.0.1:{viewer}/", additional_headers={"Origin": f"http://127.0.0.1:{viewer}"}
    ) as page:
        page.send("L ")
        received = []
        deadline = time.monotonic() + 15
        while time.monotonic() < deadline and not any('"type":"data"' in m for m in received):
            try:
                message = page.recv(timeout=1)
            except TimeoutError:
                continue
            received.append(message if isinstance(message, str) else message.decode("utf-8"))
    assert any('"type":"data"' in m for m in received), "la pestaña tardía no ha recibido la pieza"
