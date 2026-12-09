"""scripts/view.py entrega la pieza a la pestaña nueva, no a una vieja que siga abierta."""

import importlib.util
import socket
import subprocess
import sys
import threading
import time
from pathlib import Path

import pytest

pytest.importorskip("ocp_viewer")
pytest.importorskip("websockets.sync.client")
pytest.importorskip("build123d")

from build123d import Box  # noqa: E402
from websockets.sync.client import connect  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
SERVER = ROOT / "scripts" / "viewer_server.py"
REGISTER = "L "  # mensaje con el que una página se registra en el servidor


def load_view():
    spec = importlib.util.spec_from_file_location("lc_view_delivery", ROOT / "scripts" / "view.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


@pytest.fixture
def viewer(tmp_path):
    """El servidor real en un puerto libre, sin búfer y con su salida en un log."""
    port = free_port()
    log = tmp_path / "ocp-viewer.log"
    with log.open("ab") as out:
        process = subprocess.Popen(
            [sys.executable, "-u", str(SERVER), "--host", "127.0.0.1", "--port", str(port)],
            stdout=out,
            stderr=subprocess.STDOUT,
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
        yield port, log
    finally:
        process.terminate()
        process.wait(timeout=10)


@pytest.mark.slow
def test_model_goes_to_the_new_tab_not_a_stale_one(viewer, monkeypatch):
    port, log = viewer
    view = load_view()
    monkeypatch.setattr(view, "PORT", port)
    monkeypatch.setattr(view, "URL", f"http://127.0.0.1:{port}/viewer")
    monkeypatch.setattr(view, "LOG", log)

    received = {"stale": [], "new": []}

    def register(name, delay):
        time.sleep(delay)
        with connect(f"ws://127.0.0.1:{port}/") as page:
            page.send(REGISTER)
            deadline = time.monotonic() + 8
            while time.monotonic() < deadline:
                try:
                    received[name].append(page.recv(timeout=0.5))
                except TimeoutError:
                    continue
                except Exception:  # noqa: BLE001  el servidor cerró la conexión
                    return

    # Una pestaña vieja que sigue abierta y registrada (la de un comando anterior).
    stale = threading.Thread(target=register, args=("stale", 0))
    stale.start()
    deadline = time.monotonic() + 15
    while view.REGISTERED.encode() not in log.read_bytes():
        assert time.monotonic() < deadline, "la pestaña vieja no se ha registrado"
        time.sleep(0.1)

    # "Abrir el navegador" abre una pestaña nueva, que tarda un segundo en registrarse.
    new_tabs = []

    def fake_open(url):
        tab = threading.Thread(target=register, args=("new", 1.0))
        tab.start()
        new_tabs.append(tab)
        return True

    monkeypatch.setattr(view.webbrowser, "open", fake_open)

    assert view.deliver(view.Scene([Box(10, 10, 10)], ["box"]), open_page=True)

    for thread in [stale, *new_tabs]:
        thread.join(timeout=15)
    assert received["new"], "la pestaña nueva no ha recibido la pieza"
    assert not received["stale"], "la pestaña vieja ha recibido la pieza"
