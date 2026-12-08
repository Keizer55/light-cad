"""Bambu Studio integration (common/bambu.py) and the catalog's POST /api/open-in-studio.

Bambu Studio is never started: subprocess calls are replaced, and the one real worker run
points BAMBU_STUDIO at a path that does not exist. Everything is written to tmp_path.
"""

import importlib.util
import json
import subprocess
import sys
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


# ---------- per-part process settings (print.json) ----------

BASE_PROCESS = {
    "name": "0.20mm Standard @BBL A1",
    "from": "system",
    "inherits": "fdm_process_single_0.20",
    "layer_height": "0.2",
    "wall_loops": "2",
    "outer_wall_speed": ["200"],
}


def write_json(path: Path, data) -> Path:
    path.write_text(json.dumps(data), encoding="utf-8")
    return path


def print_json(path: Path, process: dict, **extra) -> Path:
    return write_json(path, {"process": process, **extra})


def test_load_overrides_is_none_without_the_file(tmp_path):
    assert bambu.load_overrides(tmp_path / "print.json") is None


def test_load_overrides_converts_numbers_and_keeps_notes(tmp_path):
    path = print_json(
        tmp_path / "print.json",
        {
            "layer_height": 0.12,
            "wall_loops": 4,
            "outer_wall_speed": ["100"],
            "brim_type": "auto_brim",
        },
        material="PLA",
        notes={"layer_height": "thin pins"},
    )
    data = bambu.load_overrides(path)
    assert data["process"] == {
        "layer_height": "0.12",
        "wall_loops": "4",
        "outer_wall_speed": ["100"],
        "brim_type": "auto_brim",
    }
    assert data["material"] == "PLA" and data["notes"] == {"layer_height": "thin pins"}


@pytest.mark.parametrize(
    ("content", "message"),
    [
        ("{not json", "not valid JSON"),
        ('{"process": {"layer_height": "0.2", "nozzle_diameter": "0.6"}}', "nozzle_diameter"),
        ('{"process": {"layer_height": {"a": 1}}}', "process.layer_height"),
        ('{"process": {"enable_support": true}}', "process.enable_support"),
        ('{"process": {"wall_loops": [4]}}', "process.wall_loops"),
        ('{"process": {}}', "'process'"),
        ('{"process": {"wall_loops": "3"}, "material": 3}', "'material'"),
        ("[]", "top level"),
    ],
)
def test_load_overrides_refuses_what_it_cannot_trust(tmp_path, content, message):
    path = tmp_path / "print.json"
    path.write_text(content, encoding="utf-8")
    with pytest.raises(ValueError, match=message):
        bambu.load_overrides(path)


def test_merged_process_replaces_overridden_keys_and_writes_only_to_out(tmp_path):
    base = write_json(tmp_path / "process.json", BASE_PROCESS)
    before = base.read_text()
    out = tmp_path / "work" / "merged.json"
    result = bambu.merged_process(
        base, {"layer_height": "0.12", "brim_type": "outer_only"}, out, "x"
    )
    assert result == out
    merged = json.loads(out.read_text())
    assert merged["layer_height"] == "0.12" and merged["brim_type"] == "outer_only"
    assert merged["wall_loops"] == "2" and merged["outer_wall_speed"] == ["200"]
    assert merged["inherits"] == BASE_PROCESS["inherits"] and merged["from"] == "system"
    assert merged["name"] == "0.20mm Standard @BBL A1 + x"
    assert base.read_text() == before
    assert sorted(p.name for p in tmp_path.iterdir()) == ["process.json", "work"]


@pytest.fixture
def slicing(tmp_path, monkeypatch):
    """scripts/slice.py with a fake Bambu Studio and print.json files under tmp_path."""
    slice_script = pytest.importorskip("scripts.slice")
    profiles = tmp_path / "profiles"
    profiles.mkdir()
    write_json(profiles / "machine.json", {"name": "A1"})
    write_json(profiles / "process.json", BASE_PROCESS)
    write_json(profiles / "filament.json", {"name": "PLA", "filament_type": ["PLA"]})
    settings = tmp_path / "settings"
    settings.mkdir()
    studio = tmp_path / "bs" / "bambu-studio.exe"
    system = studio.parent / "resources" / "profiles" / "BBL" / "process"
    system.mkdir(parents=True)
    write_json(
        system / "base.json", {"name": "fdm_process_single_0.20", "wall_loops": "2", "x": "1"}
    )
    monkeypatch.setattr(slice_script, "SLICES_DIR", tmp_path / "slices")
    monkeypatch.setattr(slice_script, "find_studio", lambda: studio)
    monkeypatch.setattr(slice_script, "piece_ids", lambda: ["a", "b", "c"])
    monkeypatch.setattr(slice_script, "overrides_path", lambda piece: settings / f"{piece}.json")
    used, beds = [], []

    def fake_plates(pieces, folder, name):
        plate = tmp_path / f"{name}.3mf"
        plate.write_text("")
        return [plate]

    def fake_slice(plate, out, profiles_used, studio, bed_type):
        used.append(json.loads(profiles_used[1].read_text()))
        beds.append(bed_type)
        out.parent.mkdir(parents=True, exist_ok=True)
        return bambu.read_slice_info(sliced_3mf(out))

    monkeypatch.setattr(slice_script, "make_plates", fake_plates)
    monkeypatch.setattr(slice_script, "slice_plate", fake_slice)

    def run(*args):
        monkeypatch.setattr("sys.argv", ["slice.py", "--profiles", str(profiles), *args])
        slice_script.main()

    return run, settings, used, tmp_path / "slices", beds


def test_slice_applies_the_print_json_of_one_piece(slicing, capsys):
    run, settings, used, slices, beds = slicing
    print_json(settings / "a.json", {"layer_height": "0.12"}, material="PETG")
    run("a")
    assert (
        used[0]["layer_height"] == "0.12" and used[0]["wall_loops"] == "2" and used[0]["x"] == "1"
    )
    assert "a print.json" in used[0]["name"]
    report = json.loads((slices / "a.report.json").read_text())
    assert report["overrides"] == {"layer_height": "0.12"}
    out = capsys.readouterr().out
    assert (
        "-> " in out
        and "layer_height" in out
        and "a/print.json is for PETG" in out
        and "PLA" in out
    )
    assert (slices / "a.process.json").is_file()


def test_slice_without_print_json_uses_the_base_profile(slicing):
    run, _, used, slices, beds = slicing
    run("a")
    assert used[0]["x"] == "1" and used[0]["wall_loops"] == "2" and "inherits" not in used[0]
    assert json.loads((slices / "a.report.json").read_text())["overrides"] == {}


def test_slice_applies_the_only_print_json_or_the_agreeing_ones_on_a_shared_plate(slicing):
    run, settings, used, *_ = slicing
    print_json(settings / "a.json", {"wall_loops": 5})
    run("a", "b")
    assert used[-1]["wall_loops"] == "5"
    print_json(settings / "b.json", {"wall_loops": "5"})
    run("a", "b", "c")
    assert used[-1]["wall_loops"] == "5"


def test_slice_refuses_two_pieces_with_different_print_json(slicing):
    run, settings, used, *_ = slicing
    print_json(settings / "a.json", {"layer_height": "0.12"})
    print_json(settings / "b.json", {"layer_height": "0.16"})
    with pytest.raises(SystemExit, match="one plate has one process"):
        run("a", "b")
    assert used == []


def test_slice_no_overrides_uses_the_base_profile(slicing):
    run, settings, used, slices, beds = slicing
    print_json(settings / "a.json", {"layer_height": "0.12"})
    print_json(settings / "b.json", {"layer_height": "0.16"})
    run("a", "b", "--no-overrides")
    assert used[0]["layer_height"] == "0.2"
    assert json.loads((slices / "plate.report.json").read_text())["overrides"] == {}


def test_slice_names_the_bad_key_of_a_print_json(slicing):
    run, settings, used, *_ = slicing
    print_json(settings / "a.json", {"nozzle_diameter": "0.6"})
    with pytest.raises(SystemExit, match="nozzle_diameter"):
        run("a")
    assert used == []


def test_slice_flattens_the_profiles_and_records_the_bed_type(slicing, capsys):
    run, _, used, slices, beds = slicing
    run("a")
    assert beds == [bambu.BED_TYPE]
    assert json.loads((slices / "a.report.json").read_text())["bed_type"] == bambu.BED_TYPE
    assert used[0]["from"] == "system" and "keys (flattened)" in capsys.readouterr().out
    run("a", "--bed-type", "Cool Plate")
    assert beds[-1] == "Cool Plate"
    with pytest.raises(SystemExit):
        run("a", "--bed-type", "Gold Plate")


def test_slice_command_passes_the_bed_type(tmp_path):
    profiles = [tmp_path / name for name in bambu.PROFILE_FILES]
    out = tmp_path / "p.gcode.3mf"
    command = bambu.slice_command(tmp_path / "s", tmp_path / "p.3mf", out, profiles)
    pairs = dict(zip(command[1:-1:2], command[2:-1:2], strict=True))
    assert pairs["--curr-bed-type"] == bambu.BED_TYPE == "Textured PEI Plate"
    command = bambu.slice_command(tmp_path / "s", tmp_path / "p.3mf", out, profiles, "Cool Plate")
    assert command[command.index("--curr-bed-type") + 1] == "Cool Plate"
    with pytest.raises(ValueError, match="unknown bed type"):
        bambu.slice_command(tmp_path / "s", tmp_path / "p.3mf", out, profiles, "Gold")


# ---------- flattening presets ----------


@pytest.fixture
def tree(tmp_path):
    system = tmp_path / "system"
    system.mkdir()
    write_json(system / "g.json", {"name": "grand", "a": "g", "b": "g", "c": "g"})
    write_json(system / "p.json", {"name": "parent", "inherits": "grand", "b": "p", "c": "p"})
    write_json(system / "inc.json", {"name": "extra", "c": "inc", "d": "inc"})
    user = tmp_path / "user"
    user.mkdir()
    return system, user


def test_flatten_preset_resolves_inherits_and_include_in_order(tree):
    system, user = tree
    preset = write_json(
        user / "mine.json",
        {"name": "mine", "inherits": "parent", "include": ["extra"], "e": "me", "c": "me"},
    )
    flat = bambu.flatten_preset(preset, "process", [system])
    assert flat == {
        "name": "mine",
        "type": "process",
        "a": "g",
        "b": "p",  # parent over grandparent
        "c": "me",  # own over include over parent
        "d": "inc",
        "e": "me",
        "from": "User",
    }
    flat_include = bambu.flatten_preset(
        write_json(user / "i.json", {"name": "i", "inherits": "parent", "include": ["extra"]}),
        "process",
        [system],
    )
    assert flat_include["c"] == "inc"


def test_flatten_preset_without_inherits_is_the_same_keys(tree):
    _, user = tree
    preset = write_json(user / "x.json", {"name": "x", "type": "filament", "k": "v"})
    assert bambu.flatten_preset(preset, "filament", []) == {
        "name": "x",
        "type": "filament",
        "k": "v",
        "from": "User",
    }


def test_flatten_preset_keeps_a_system_copy_as_system(tree):
    # The command line takes the machine's system name from `name` when `from` is "system"
    system, user = tree
    write_json(system / "tpl.json", {"name": "tpl", "from": "system", "instantiation": "false"})
    preset = write_json(
        user / "machine.json",
        {"name": "Printer 0.4", "from": "system", "inherits": "tpl", "instantiation": "true"},
    )
    flat = bambu.flatten_preset(preset, "machine", [system])
    assert flat["from"] == "system" and flat["name"] == "Printer 0.4" and "inherits" not in flat


def test_flatten_preset_points_a_user_preset_at_its_nearest_system_preset(tree):
    # ...and from `inherits` when it is a user preset: without it the process is "not compatible"
    system, user = tree
    write_json(system / "tpl.json", {"name": "tpl", "from": "system", "instantiation": "false"})
    write_json(
        system / "base.json",
        {"name": "Printer 0.4", "from": "system", "inherits": "tpl", "instantiation": "true"},
    )
    write_json(user / "mid.json", {"name": "mid", "from": "User", "inherits": "Printer 0.4"})
    preset = write_json(user / "mine.json", {"name": "mine", "from": "User", "inherits": "mid"})
    flat = bambu.flatten_preset(preset, "machine", [system])
    assert flat["from"] == "User" and flat["inherits"] == "Printer 0.4" and flat["name"] == "mine"
    # a user preset with no system ancestor stays standalone
    lone = write_json(user / "lone.json", {"name": "lone", "from": "User"})
    assert "inherits" not in bambu.flatten_preset(lone, "machine", [system])


def test_flatten_preset_looks_in_its_own_folder_first(tree):
    system, user = tree
    write_json(user / "parent.json", {"name": "parent", "b": "own folder"})
    preset = write_json(user / "m.json", {"name": "m", "inherits": "parent"})
    assert bambu.flatten_preset(preset, "process", [system])["b"] == "own folder"


def test_flatten_preset_refuses_cycles_missing_parents_and_deep_chains(tree):
    system, user = tree
    write_json(system / "c1.json", {"name": "c1", "inherits": "c2"})
    write_json(system / "c2.json", {"name": "c2", "inherits": "c1"})
    preset = write_json(user / "m.json", {"name": "m", "inherits": "c1"})
    with pytest.raises(ValueError, match="cycle"):
        bambu.flatten_preset(preset, "process", [system])
    preset = write_json(user / "m.json", {"name": "m", "inherits": "nowhere"})
    with pytest.raises(ValueError, match=r"'nowhere'.*not found in.*system"):
        bambu.flatten_preset(preset, "process", [system])
    for n in range(bambu.MAX_INHERIT_DEPTH + 1):
        write_json(system / f"d{n}.json", {"name": f"d{n}", "inherits": f"d{n + 1}"})
    preset = write_json(user / "m.json", {"name": "m", "inherits": "d0"})
    with pytest.raises(ValueError, match="levels"):
        bambu.flatten_preset(preset, "process", [system])
    with pytest.raises(ValueError, match="unknown preset kind"):
        bambu.flatten_preset(preset, "printer", [system])


def test_system_profile_dirs_follows_each_install_layout(tmp_path):
    windows = tmp_path / "win"
    (windows / "resources" / "profiles" / "BBL" / "process").mkdir(parents=True)
    exe = windows / "bambu-studio.exe"
    assert bambu.system_profile_dirs(exe, "process") == [
        windows / "resources" / "profiles" / "BBL" / "process"
    ]
    assert bambu.system_profile_dirs(exe, "filament") == []
    mac = tmp_path / "BambuStudio.app" / "Contents"
    (mac / "Resources" / "profiles" / "BBL" / "machine").mkdir(parents=True)
    assert bambu.system_profile_dirs(mac / "MacOS" / "BambuStudio", "machine") == [
        mac / "Resources" / "profiles" / "BBL" / "machine"
    ]
    with pytest.raises(ValueError, match="unknown preset kind"):
        bambu.system_profile_dirs(exe, "printer")


# ---------- arranging multi-plate 3MF ----------


def test_arrange_plates_runs_bambu_cli_with_arrange_and_orient_zero(tmp_path, monkeypatch):
    p1 = tmp_path / "a-plate1.3mf"
    p2 = tmp_path / "a-plate2.3mf"
    p1.write_bytes(b"1")
    p2.write_bytes(b"2")
    out = tmp_path / "out" / "a.3mf"
    studio = tmp_path / "bambu-studio.exe"
    studio.write_text("")
    empty_profiles = tmp_path / "no-profiles"
    seen = {}

    def ok(command, **kw):
        seen["cmd"] = command
        seen["kw"] = kw
        out.write_bytes(b"arranged")
        return subprocess.CompletedProcess(command, 0, "", "")

    monkeypatch.setattr(bambu.subprocess, "run", ok)
    got = bambu.arrange_plates([p1, p2], out, studio=studio, profiles_dir=empty_profiles)
    assert got == out
    assert seen["cmd"][:5] == [str(studio), "--arrange", "1", "--orient", "0"]
    assert "--load-settings" not in seen["cmd"]
    assert seen["cmd"][-2:] == [str(p1), str(p2)]
    assert seen["kw"]["timeout"] == bambu.ARRANGE_TIMEOUT

    def fail(command, **kw):
        out.unlink(missing_ok=True)
        return subprocess.CompletedProcess(command, 2, "", "boom")

    monkeypatch.setattr(bambu.subprocess, "run", fail)
    with pytest.raises(RuntimeError, match="boom"):
        bambu.arrange_plates([p1, p2], out, studio=studio, profiles_dir=empty_profiles)

    def timeout(command, **kw):
        raise subprocess.TimeoutExpired(command, kw["timeout"])

    monkeypatch.setattr(bambu.subprocess, "run", timeout)
    with pytest.raises(RuntimeError, match="took more than"):
        bambu.arrange_plates([p1, p2], out, studio=studio, profiles_dir=empty_profiles)


def test_arrange_plates_loads_flattened_machine_and_process_when_present(tmp_path, monkeypatch):
    profiles = tmp_path / "profiles"
    profiles.mkdir()
    (profiles / "machine.json").write_text(
        json.dumps({"name": "A1", "from": "system", "type": "machine"}), encoding="utf-8"
    )
    (profiles / "process.json").write_text(
        json.dumps({"name": "0.20", "from": "system", "type": "process"}), encoding="utf-8"
    )
    p1 = tmp_path / "p1.3mf"
    p1.write_bytes(b"1")
    out = tmp_path / "arranged.3mf"
    studio = tmp_path / "bambu-studio.exe"
    studio.write_text("")
    seen = {}

    def ok(command, **kw):
        seen["cmd"] = command
        idx = command.index("--load-settings")
        machine_p, process_p = command[idx + 1].split(";")
        seen["machine"] = json.loads(Path(machine_p).read_text(encoding="utf-8"))
        seen["process"] = json.loads(Path(process_p).read_text(encoding="utf-8"))
        out.write_bytes(b"arranged")
        return subprocess.CompletedProcess(command, 0, "", "")

    monkeypatch.setattr(bambu.subprocess, "run", ok)
    bambu.arrange_plates([p1], out, studio=studio, profiles_dir=profiles)
    assert seen["machine"]["from"] == "system"
    assert seen["process"]["from"] == "system"
    assert "--arrange" in seen["cmd"] and "--orient" in seen["cmd"]


def test_plate_script_arranges_multi_plate_before_opening(tmp_path, monkeypatch):
    path = ROOT / "scripts" / "plate.py"
    spec = importlib.util.spec_from_file_location("lc_plate", path)
    plate_mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(plate_mod)

    p1 = tmp_path / "p-plate1.3mf"
    p2 = tmp_path / "p-plate2.3mf"
    arranged = tmp_path / "p.3mf"
    p1.write_bytes(b"1")
    p2.write_bytes(b"2")
    opened = []

    monkeypatch.setattr(plate_mod, "make_plates", lambda pieces, folder, name: [p1, p2])
    monkeypatch.setattr(
        plate_mod,
        "arrange_plates",
        lambda paths, out: arranged.write_bytes(b"ok") and arranged or arranged,
    )
    monkeypatch.setattr(plate_mod, "open_in_studio", lambda paths: opened.append(paths))
    argv = ["plate.py", "calibration-fit", "--name", "p", "--out", str(tmp_path), "--open"]
    monkeypatch.setattr(sys, "argv", argv)
    plate_mod.main()

    assert opened == [[arranged]]
    assert arranged.is_file()
    assert not p1.exists() and not p2.exists()
