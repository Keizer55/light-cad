"""Optional FEAther «Resistencia» panel: opt-in only, never part of validation."""

import importlib.util
import json
import threading
from http.client import HTTPConnection
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _load_serve():
    path = ROOT / "scripts" / "serve_catalog.py"
    spec = importlib.util.spec_from_file_location("lc_serve_catalog_feather", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_catalog_feather_stl_api(tmp_path):
    serve = _load_serve()
    calls = []

    def fake_feather_stl(piece, params):
        calls.append((piece, params))
        return f"{piece}-abc123def456.stl", "abc123def456" + "0" * 52, b"solid fake\nendsolid\n"

    site = tmp_path / "site"
    site.mkdir()
    (site / "index.html").write_text("<html></html>", encoding="utf-8")
    server = serve.make_server("127.0.0.1", 0, site, feather_stl=fake_feather_stl)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:

        def post(path, body, origin=True):
            conn = HTTPConnection("127.0.0.1", port, timeout=5)
            headers = {"Content-Type": "application/json"}
            if origin:
                headers["Origin"] = f"http://127.0.0.1:{port}"
            conn.request("POST", path, body=json.dumps(body), headers=headers)
            response = conn.getresponse()
            data = response.read()
            result = response.status, dict(response.getheaders()), data
            conn.close()
            return result

        status, headers, data = post(
            "/api/feather/stl", {"piece": "calibration-holes", "params": {}}
        )
        assert status == 200
        assert data.startswith(b"solid fake")
        assert headers["Content-Type"] == "model/stl"
        assert 'filename="calibration-holes-abc123def456.stl"' in headers[
            "Content-Disposition"
        ]
        assert headers["X-Light-Cad-Fingerprint"].startswith("abc123def456")
        assert calls == [("calibration-holes", {})]

        # Strict body, unknown piece and foreign origin are refused before
        # the worker runs: nothing is exported unless explicitly asked.
        assert post("/api/feather/stl", {"piece": "calibration-holes"})[0] == 400
        assert (
            post(
                "/api/feather/stl",
                {"piece": "calibration-holes", "params": {}, "extra": 1},
            )[0]
            == 400
        )
        assert post("/api/feather/stl", {"piece": "nope", "params": {}})[0] == 404
        assert (
            post(
                "/api/feather/stl",
                {"piece": "calibration-holes", "params": {}},
                origin=False,
            )[0]
            == 403
        )
        assert calls == [("calibration-holes", {})]
    finally:
        server.shutdown()
        server.server_close()


def test_feather_panel_is_opt_in_and_lazy():
    app = (ROOT / "web" / "app.js").read_text(encoding="utf-8")
    assert "Resistencia (FEAther, opcional)" in app
    assert "Descargar STL para FEAther" in app
    assert "abrir FEAther en pestaña nueva" in app
    # The panel is a collapsed <details> (no `open`) and the iframe is only
    # created on first toggle: no network until the user opts in.
    panel = app.split("function buildFeatherPanel", 1)[1].split(
        "function buildValidationPanel", 1
    )[0]
    assert 'class: "params-card versions-card feather-card"' in panel
    assert 'open: ""' not in panel
    assert 'addEventListener("toggle"' in panel
    assert "frameLoaded" in panel
    # FEA is not part of validation: no checklist entry, no badge nagging.
    validation = (ROOT / "light_cad" / "validation.py").read_text(encoding="utf-8")
    assert "feather" not in validation.lower()
    assert "resistencia" not in validation.lower()
