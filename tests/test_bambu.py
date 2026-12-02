"""Bambu Studio integration (common/bambu.py) and the catalog's POST /api/open-in-studio.

Bambu Studio is never started: subprocess calls are replaced, and the one real worker run
points BAMBU_STUDIO at a path that does not exist. Everything is written to tmp_path.
"""

import importlib.util
import json
import subprocess
import threading
import zipfile
from http.client import HTTPConnection
from pathlib import Path

import pytest

pytest.importorskip("build123d")  # common.parts, which common.bambu imports, needs it

from common import bambu  # noqa: E402
from common.parts import ROOT  # noqa: E402

SLICE_INFO = """<?xml version="1.0" encoding="UTF-8"?>
<config>
  <header><header_item key="X-BBL-Client-Version" value="02.00.00.00"/></header>
  <plate>
    <metadata key="index" value="1"/>
    <metadata key="prediction" value="3725"/>
    <metadata key="weight" value="12.34"/>
    <metadata key="outside" value="false"/>
    <metadata key="support_used" value="true"/>
    <filament id="1" type="PLA" used_m="3.10" used_g="9.00"/>
    <filament id="2" type="PLA" used_m="1.00" used_g="3.34"/>
    <warning msg="Thin walls may not print" level="1"/>
  </plate>
</config>
"""


def sliced_3mf(path: Path, info: str = SLICE_INFO) -> Path:
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("Metadata/slice_info.config", info)
        archive.writestr("Metadata/plate_1.gcode", "; gcode")
    return path


# ---------- finding and opening Bambu Studio ----------


def test_find_studio_uses_the_variable_then_the_install_folder(tmp_path, monkeypatch):
    exe = tmp_path / "bambu-studio.exe"
    exe.write_text("")
    monkeypatch.setenv(bambu.ENV_VAR, str(exe))
    assert bambu.find_studio() == exe

    monkeypatch.setenv(bambu.ENV_VAR, str(tmp_path / "missing.exe"))
    with pytest.raises(SystemExit, match="does not exist"):
        bambu.find_studio()

    monkeypatch.delenv(bambu.ENV_VAR)
    monkeypatch.setattr(bambu, "_candidates", lambda: [tmp_path / "nope.exe", exe])
    assert bambu.find_studio() == exe

    monkeypatch.setattr(bambu, "_candidates", lambda: [])
    with pytest.raises(SystemExit, match=bambu.ENV_VAR):
        bambu.find_studio()


def test_an_empty_variable_counts_as_unset(tmp_path, monkeypatch):
    exe = tmp_path / "studio"
    exe.write_text("")
    monkeypatch.setenv(bambu.ENV_VAR, "  ")
    monkeypatch.setattr(bambu, "_candidates", lambda: [exe])
    assert bambu.find_studio() == exe


def test_open_in_studio_detaches_and_does_not_share_the_callers_streams(tmp_path, monkeypatch):
    calls = []
    monkeypatch.setattr(bambu.subprocess, "Popen", lambda args, **kw: calls.append((args, kw)))
    studio = tmp_path / "studio"
    bambu.open_in_studio([tmp_path / "a.3mf", tmp_path / "b.3mf"], studio)
    ((args, kw),) = calls
    assert args == [str(studio), str(tmp_path / "a.3mf"), str(tmp_path / "b.3mf")]
    for stream in ("stdin", "stdout", "stderr"):
        assert kw[stream] is subprocess.DEVNULL
    assert "shell" not in kw


# ---------- profiles and the command line ----------


def test_profile_paths_names_what_is_missing(tmp_path):
    (tmp_path / "machine.json").write_text("{}")
    with pytest.raises(SystemExit, match="process.json, filament.json"):
        bambu.profile_paths(tmp_path)
    for name in ("process.json", "filament.json"):
        (tmp_path / name).write_text("{}")
    assert [p.name for p in bambu.profile_paths(tmp_path)] == list(bambu.PROFILE_FILES)


def test_slice_command_keeps_our_layout_and_loads_the_three_profiles(tmp_path):
    profiles = [tmp_path / name for name in bambu.PROFILE_FILES]
    out = tmp_path / "slices" / "p.gcode.3mf"
    command = bambu.slice_command(tmp_path / "studio", tmp_path / "p.3mf", out, profiles)
    assert command[0] == str(tmp_path / "studio") and command[-1] == str(tmp_path / "p.3mf")
    pairs = dict(zip(command[1:-1:2], command[2:-1:2], strict=True))
    assert pairs["--arrange"] == "0" and pairs["--orient"] == "0"
    assert pairs["--load-settings"] == f"{profiles[0]};{profiles[1]}"
    assert pairs["--load-filaments"] == str(profiles[2])
    assert pairs["--outputdir"] == str(out.parent) and pairs["--export-3mf"] == out.name


# ---------- reading what Bambu Studio reports ----------


def test_read_slice_info_gives_time_filament_and_warnings(tmp_path):
    (report,) = bambu.read_slice_info(sliced_3mf(tmp_path / "s.gcode.3mf"))
    assert report.index == 1 and report.seconds == 3725
    assert report.grams == pytest.approx(12.34) and report.metres == pytest.approx(4.10)
    assert report.supports and not report.outside
    assert report.warnings == ["Thin walls may not print"]
    assert report.summary() == (
        "plate 1: 1 h 02 min · 12.3 g (4.10 m) · uses supports · Thin walls may not print"
    )


def test_read_slice_info_tolerates_missing_values_and_flags_outside(tmp_path):
    info = '<config><plate><metadata key="outside" value="true"/></plate></config>'
    (report,) = bambu.read_slice_info(sliced_3mf(tmp_path / "s.gcode.3mf", info))
    assert report.seconds is None and report.grams is None and report.metres is None
    assert report.summary() == "plate 1: ? · ? · OUTSIDE THE PLATE"


def test_read_slice_info_needs_the_metadata(tmp_path):
    path = tmp_path / "plain.3mf"
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("3D/3dmodel.model", "")
    with pytest.raises(ValueError, match="slice_info"):
        bambu.read_slice_info(path)


def test_slice_plate_reports_on_success_and_explains_a_failure(tmp_path, monkeypatch):
    profiles = [tmp_path / name for name in bambu.PROFILE_FILES]
    out = tmp_path / "slices" / "p.gcode.3mf"

    def ok(command, **kw):
        assert "shell" not in kw and kw["timeout"] == bambu.SLICE_TIMEOUT
        sliced_3mf(out)
        return subprocess.CompletedProcess(command, 0, "", "")

    monkeypatch.setattr(bambu.subprocess, "run", ok)
    (report,) = bambu.slice_plate(tmp_path / "p.3mf", out, profiles, tmp_path / "studio")
    assert report.seconds == 3725

    def fails(command, **kw):
        out.unlink(missing_ok=True)
        (out.parent / "result.json").write_text(
            json.dumps({"return_code": -50, "error_string": "Some objects are outside the plate"})
        )
        return subprocess.CompletedProcess(command, 206, "", "")

    monkeypatch.setattr(bambu.subprocess, "run", fails)
    with pytest.raises(RuntimeError, match=r"outside the plate \(code -50\)"):
        bambu.slice_plate(tmp_path / "p.3mf", out, profiles, tmp_path / "studio")

    def times_out(command, **kw):
        raise subprocess.TimeoutExpired(command, kw["timeout"])

    monkeypatch.setattr(bambu.subprocess, "run", times_out)
    with pytest.raises(RuntimeError, match="took more than"):
        bambu.slice_plate(tmp_path / "p.3mf", out, profiles, tmp_path / "studio")


# ---------- the catalog route ----------


def load_serve():
    path = ROOT / "scripts" / "serve_catalog.py"
    module_spec = importlib.util.spec_from_file_location("lc_serve_catalog", path)
    module = importlib.util.module_from_spec(module_spec)
    module_spec.loader.exec_module(module)
    return module


@pytest.fixture
def studio_api(tmp_path):
    serve = load_serve()
    opened, regenerated = [], []

    def fake_open(piece, params):
        opened.append((piece, params))
        return {"files": [f"{piece}.3mf"]}

    def fake_regen(piece, params, regen_dir):
        regenerated.append(piece)
        return {}

    server = serve.make_server(
        "127.0.0.1", 0, tmp_path, regenerate=fake_regen, open_in_studio=fake_open
    )
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()

    def post(body, origin=None, path="/api/open-in-studio"):
        payload = json.dumps(body).encode()
        connection = HTTPConnection("127.0.0.1", port, timeout=10)
        try:
            connection.request(
                "POST",
                path,
                body=payload,
                headers={
                    "Origin": origin or f"http://127.0.0.1:{port}",
                    "Content-Type": "application/json",
                    "Content-Length": str(len(payload)),
                },
            )
            response = connection.getresponse()
            return response.status, json.loads(response.read() or b"null")
        finally:
            connection.close()

    yield post, opened, regenerated
    server.shutdown()
    server.server_close()
    thread.join(timeout=10)


def test_open_in_studio_route_takes_a_validated_request(studio_api):
    post, opened, regenerated = studio_api
    status, body = post({"piece": "lotus11-rear-wheel", "params": {"BORE_SHRINK": 0.4}})
    assert status == 200 and body == {"files": ["lotus11-rear-wheel.3mf"]}
    assert opened == [("lotus11-rear-wheel", {"BORE_SHRINK": 0.4})] and regenerated == []


@pytest.mark.parametrize(
    ("body", "origin", "status"),
    [
        ({"piece": "lotus11-rear-wheel", "params": {}}, "https://evil.example", 403),
        ({"piece": "../../etc", "params": {}}, None, 404),
        ({"piece": "lotus11-rear-wheel", "params": {"EVIL": 1}}, None, 400),
        ({"piece": "lotus11-rear-wheel"}, None, 400),
    ],
)
def test_open_in_studio_route_refuses_what_regenerate_refuses(studio_api, body, origin, status):
    post, opened, _ = studio_api
    assert post(body, origin=origin)[0] == status
    assert opened == []


def test_open_in_studio_worker_builds_the_plate_and_reports_a_missing_studio(tmp_path, monkeypatch):
    serve = load_serve()
    monkeypatch.setenv(bambu.ENV_VAR, str(tmp_path / "no-studio.exe"))  # never the real app
    with pytest.raises(serve.RequestError) as error:
        serve.run_open_in_studio("calibration-fit", {}, tmp_path / "plates")
    assert error.value.status == 422 and "does not exist" in str(error.value)
    assert list((tmp_path / "plates" / "calibration-fit").glob("*/calibration-fit.3mf"))
