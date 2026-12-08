"""The catalog's print panel: manifest data, the README parsers and POST /api/slice.

Everything generated goes to tmp_path; no real slicer or Bambu Studio is started.
"""

import importlib.util
import json
import os
import subprocess
import threading
from http.client import HTTPConnection

import pytest

pytest.importorskip("build123d")

from common import spec  # noqa: E402
from common.parts import ROOT, RequestError, load_module  # noqa: E402

PIECE = "calibration-fit"


def load_script(name: str):
    path = ROOT / "scripts" / f"{name}.py"
    module_spec = importlib.util.spec_from_file_location(f"lc_{name}", path)
    module = importlib.util.module_from_spec(module_spec)
    module_spec.loader.exec_module(module)
    return module


ISSUES = """\
# Part

## Print issues

Intro text.

| Date | Print | Symptom | Measured | Cause (a-d) | Fix tried | Result |
| --- | --- | --- | --- | --- | --- | --- |
| | | | | | | pending |
| 2026-12-01 | #1 | Warped corner | 0.4 mm lift | c | Brim | pending |

## Next
"""


def test_print_issues_drops_the_template_row():
    table = spec.print_issues(ISSUES)
    assert table["columns"][2] == "Symptom"
    assert table["rows"] == [
        ["2026-12-01", "#1", "Warped corner", "0.4 mm lift", "c", "Brim", "pending"]
    ]


def test_print_issues_empty_and_missing():
    empty = ISSUES.replace(
        "| 2026-12-01 | #1 | Warped corner | 0.4 mm lift | c | Brim | pending |\n", ""
    )
    assert spec.print_issues(empty)["rows"] == []
    assert spec.print_issues("# Part\n\n## Prints\n") is None


def test_slicer_table_rows():
    markdown = (
        "#### Slicer settings\n\n| Setting | Value | Why | Source |\n| --- | --- | --- | --- |\n"
        "| `wall_loops` | 4 | strength | user |\n| | | | |\n"
    )
    table = spec.slicer_table(markdown)
    assert table["rows"] == [["`wall_loops`", "4", "strength", "user"]]
    assert spec.slicer_table("# nothing") is None


def test_print_panel_of_a_real_piece(tmp_path):
    build = load_script("build_catalog")
    module = load_module(PIECE)
    readme = (ROOT / "projects" / PIECE / "README.md").read_text(encoding="utf-8")
    panel = build.print_panel(PIECE, module, readme)
    assert set(panel) == {"facts", "settings", "issues", "slicer_table"}
    block = panel["facts"]["blocks"][0]
    assert block["name"] == PIECE and block["size_mm"][0] > 0
    assert "overhang_mm2" in block and "warnings" in block
    json.dumps(panel)  # the manifest has to serialise it


def test_print_panel_reads_print_json_and_reports_a_bad_one(tmp_path):
    build = load_script("build_catalog")
    module = load_module(PIECE)
    folder = tmp_path / PIECE
    folder.mkdir()
    (folder / "print.json").write_text(
        json.dumps({"process": {"wall_loops": 4}, "notes": {"wall_loops": "strength"}}),
        encoding="utf-8",
    )
    good = build.print_panel(PIECE, module, "", piece_dir=tmp_path)
    assert good["settings"]["process"] == {"wall_loops": "4"}
    assert good["issues"] is None
    (folder / "print.json").write_text('{"process": {"not_a_key": 1}}', encoding="utf-8")
    bad = build.print_panel(PIECE, module, "", piece_dir=tmp_path)
    assert "unknown process key" in bad["settings"]["error"]
    assert bad["facts"]["blocks"]  # the facts are not lost


def test_print_panel_facts_failure_is_recorded(monkeypatch):
    build = load_script("build_catalog")

    def broken(*args, **kwargs):
        raise ValueError("boom")

    monkeypatch.setattr(build, "print_shapes", broken)
    panel = build.print_panel(PIECE, object(), "")
    assert panel["facts"] == {"error": "ValueError: boom"}


# ---------- POST /api/slice ----------


@pytest.fixture
def api(tmp_path):
    serve = load_script("serve_catalog")
    calls = []

    def fake_slice(piece):
        calls.append(piece)
        return {"reports": [{"plate": f"{piece}.3mf", "plates": []}], "log": ["done"]}

    site = tmp_path / "site"
    site.mkdir()
    server = serve.make_server("127.0.0.1", 0, site, slice_piece=fake_slice)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()

    def post(body, headers=None):
        payload = json.dumps(body).encode()
        sent = {
            "Origin": f"http://127.0.0.1:{port}",
            "Content-Type": "application/json",
            "Content-Length": str(len(payload)),
        }
        sent.update(headers or {})
        connection = HTTPConnection("127.0.0.1", port, timeout=10)
        try:
            connection.request("POST", "/api/slice", body=payload, headers=sent)
            response = connection.getresponse()
            return response.status, json.loads(response.read())
        finally:
            connection.close()

    yield post, calls
    server.shutdown()
    server.server_close()
    thread.join(timeout=10)


def test_slice_route_calls_the_slicer(api):
    post, calls = api
    status, body = post({"piece": PIECE, "params": {}})
    assert status == 200 and body["log"] == ["done"]
    assert calls == [PIECE]


def test_slice_route_refuses_foreign_origin_unknown_piece_and_params(api):
    post, calls = api
    assert post({"piece": PIECE, "params": {}}, {"Origin": "http://evil.example"})[0] == 403
    assert post({"piece": "no-such-piece", "params": {}})[0] == 404
    status, body = post({"piece": "lotus11-rear-wheel", "params": {"BORE_SHRINK": 0.4}})
    assert status == 422 and "solo se lamina" in body["error"]
    assert calls == []


def test_slice_route_reports_a_failure_as_422(tmp_path):
    serve = load_script("serve_catalog")

    def failing(piece):
        raise RequestError("Bambu Studio not found", 422)

    server = serve.make_server("127.0.0.1", 0, tmp_path, slice_piece=failing)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        payload = json.dumps({"piece": PIECE, "params": {}}).encode()
        connection = HTTPConnection("127.0.0.1", port, timeout=10)
        connection.request(
            "POST",
            "/api/slice",
            body=payload,
            headers={
                "Origin": f"http://127.0.0.1:{port}",
                "Content-Type": "application/json",
                "Content-Length": str(len(payload)),
            },
        )
        response = connection.getresponse()
        assert response.status == 422
        assert json.loads(response.read())["error"] == "Bambu Studio not found"
        connection.close()
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=10)


# ---------- run_slice ----------


def _completed(code=0, out="", err=""):
    return subprocess.CompletedProcess([], code, out, err)


def test_run_slice_returns_the_reports_of_this_run(monkeypatch, tmp_path):
    serve = load_script("serve_catalog")
    stale = tmp_path / f"{PIECE}.report.json"
    other = tmp_path / f"{PIECE}-2.report.json"  # another piece's name, never ours
    stale.write_text("{}", encoding="utf-8")
    other.write_text('{"plate": "x"}', encoding="utf-8")
    old = 1_000_000_000
    os.utime(stale, (old, old))
    seen = {}

    def fake_run(command, **kwargs):
        seen["command"], seen["kwargs"] = command, kwargs
        report = {"plate": f"{PIECE}.3mf", "plates": [{"index": 1, "seconds": 600}]}
        stale.write_text(json.dumps(report), encoding="utf-8")
        return _completed(out="a\n\nb\nSliced: x\n")

    monkeypatch.setattr(serve.subprocess, "run", fake_run)
    result = serve.run_slice(PIECE, slices_dir=tmp_path)
    assert result["reports"] == [
        {"plate": f"{PIECE}.3mf", "plates": [{"index": 1, "seconds": 600}]}
    ]
    assert result["log"] == ["a", "b", "Sliced: x"]
    assert seen["command"][1:2] == ["-I"] and seen["command"][-1] == PIECE
    assert seen["kwargs"]["cwd"] == serve.ROOT
    assert seen["kwargs"]["timeout"] > serve.SLICE_TIMEOUT
    assert set(seen["kwargs"]["env"]) <= set(serve.STUDIO_ENV)


def test_run_slice_failure_and_missing_report(monkeypatch, tmp_path):
    serve = load_script("serve_catalog")
    monkeypatch.setattr(
        serve.subprocess,
        "run",
        lambda *a, **k: _completed(2, "ok\n", "x\nBambu Studio not found\n"),
    )
    with pytest.raises(RequestError) as error:
        serve.run_slice(PIECE, slices_dir=tmp_path)
    assert error.value.status == 422 and "Bambu Studio not found" in str(error.value)

    monkeypatch.setattr(serve.subprocess, "run", lambda *a, **k: _completed(0, "fine\n"))
    with pytest.raises(RequestError, match="no report"):
        serve.run_slice(PIECE, slices_dir=tmp_path)

    def timeout(*args, **kwargs):
        raise subprocess.TimeoutExpired("slice", 1)

    monkeypatch.setattr(serve.subprocess, "run", timeout)
    with pytest.raises(RequestError) as error:
        serve.run_slice(PIECE, slices_dir=tmp_path)
    assert error.value.status == 504


# ---------- POST /api/plate-preset ----------


@pytest.fixture
def preset_api(tmp_path):
    serve = load_script("serve_catalog")
    calls = []

    def fake_preset(preset, action):
        calls.append((preset, action))
        if action == "open":
            return {"files": [f"{preset}.3mf"]}
        return {"reports": [{"plate": f"{preset}.3mf", "plates": []}], "log": ["done"]}

    site = tmp_path / "site"
    site.mkdir()
    server = serve.make_server("127.0.0.1", 0, site, plate_preset=fake_preset)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()

    def post(body, headers=None, raw=None):
        payload = raw if raw is not None else json.dumps(body).encode()
        sent = {
            "Origin": f"http://127.0.0.1:{port}",
            "Content-Type": "application/json",
            "Content-Length": str(len(payload)),
        }
        sent.update(headers or {})
        connection = HTTPConnection("127.0.0.1", port, timeout=10)
        try:
            connection.request("POST", "/api/plate-preset", body=payload, headers=sent)
            response = connection.getresponse()
            return response.status, json.loads(response.read())
        finally:
            connection.close()

    yield post, calls, server
    server.shutdown()
    server.server_close()
    thread.join(timeout=10)


def test_plate_preset_route_dispatches_open_and_slice(preset_api):
    post, calls, _ = preset_api
    status, body = post({"preset": "calibration", "action": "open"})
    assert status == 200 and body == {"files": ["calibration.3mf"]}
    status, body = post({"preset": "calibration", "action": "slice"})
    assert status == 200 and body["log"] == ["done"]
    assert calls == [("calibration", "open"), ("calibration", "slice")]


def test_plate_preset_route_validates_headers_schema_and_lock(preset_api):
    post, calls, server = preset_api
    payload = {"preset": "calibration", "action": "open"}
    assert post(payload, {"Origin": "http://evil.example"})[0] == 403
    assert post(payload, {"Host": "evil.example"})[0] == 403
    assert post(payload, {"Content-Type": "text/plain"})[0] == 415
    assert post({"preset": "unknown", "action": "open"})[0] == 400
    assert post({"preset": "calibration", "action": "delete"})[0] == 400
    assert post({"preset": "calibration", "action": "open", "extra": 1})[0] == 400
    assert calls == []

    assert server.regen_lock.acquire(blocking=False)
    try:
        status, body = post({"preset": "calibration", "action": "open"})
        assert status == 429 and "another rebuild" in body["error"]
    finally:
        server.regen_lock.release()


def test_run_plate_preset_open_and_slice(monkeypatch, tmp_path):
    serve = load_script("serve_catalog")
    seen = {}

    def fake_open(command, **kwargs):
        seen["open_cmd"] = command
        (tmp_path / "calibration.3mf").write_bytes(b"3mf")
        return _completed(out="Plate: calibration.3mf\n")

    monkeypatch.setattr(serve.subprocess, "run", fake_open)
    result = serve.run_plate_preset("calibration", "open", plates_dir=tmp_path)
    assert result == {"files": ["calibration.3mf"]}
    assert seen["open_cmd"][-4:] == ["--name", "calibration", "--open", "--out"] or (
        "--open" in seen["open_cmd"]
        and "--name" in seen["open_cmd"]
        and str(tmp_path) in seen["open_cmd"]
    )

    def fake_slice(command, **kwargs):
        seen["slice_cmd"] = command
        (tmp_path / "calibration.report.json").write_text(
            json.dumps({"plate": "calibration.3mf", "plates": [{"index": 1}]}),
            encoding="utf-8",
        )
        return _completed(out="Sliced: calibration.gcode.3mf\n")

    monkeypatch.setattr(serve.subprocess, "run", fake_slice)
    sliced = serve.run_plate_preset("calibration", "slice", slices_dir=tmp_path)
    assert sliced["reports"] == [{"plate": "calibration.3mf", "plates": [{"index": 1}]}]
    assert seen["slice_cmd"][-2:] == ["--name", "calibration"]

    with pytest.raises(RequestError) as bad_preset:
        serve.run_plate_preset("other", "open")
    assert bad_preset.value.status == 400
    with pytest.raises(RequestError) as bad_action:
        serve.run_plate_preset("calibration", "bogus")
    assert bad_action.value.status == 400
