"""scripts/doctor.py: every check with fakes; nothing touches the real network or programs."""

import importlib.util
import json
import socket
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SECRET_CODE = "s3cr3t-c0de-12345678"


@pytest.fixture(scope="module")
def doctor():
    spec = importlib.util.spec_from_file_location("lc_doctor", ROOT / "scripts" / "doctor.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture(autouse=True)
def _no_real_secrets_file(monkeypatch):
    """Never read the repo's real secrets file: the printer check sees an empty one."""
    printer = pytest.importorskip("light_cad.printer")
    monkeypatch.setattr(printer, "read_secrets_file", lambda path: {})


def write_json(path: Path, data: dict) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data), encoding="utf-8")
    return path


def fake_profiles(tmp_path: Path, nozzle="0.4", model="Bambu Lab A1") -> tuple[Path, Path]:
    """User presets (machine inherits from a fake system dir) and the system folder."""
    system = tmp_path / "system"
    write_json(
        system / "machine" / "base.json",
        {"name": "Base A1", "printer_model": model, "printer_variant": nozzle, "extra": "1"},
    )
    folder = tmp_path / "profiles"
    write_json(
        folder / "machine.json",
        {"name": "mine", "inherits": "Base A1", "nozzle_diameter": [nozzle]},
    )
    write_json(
        folder / "process.json",
        {"name": "proc", "layer_height": "0.2", "elefant_foot_compensation": "0.15"},
    )
    write_json(folder / "filament.json", {"name": "fil", "filament_type": ["PLA"]})
    return folder, system


def only(checks, kind):
    return next(c for c in checks if c.name == f"Preset {kind}")


def test_python_versions(doctor, tmp_path):
    venv = tmp_path / ".venv"
    assert doctor.check_python((3, 14, 0), venv, tmp_path).status == doctor.OK
    assert doctor.check_python((3, 14, 0), tmp_path / "other", tmp_path).status == doctor.WARN
    assert doctor.check_python((3, 15, 0), venv, tmp_path).status == doctor.FAIL
    assert doctor.check_python((3, 10, 0), venv, tmp_path).status == doctor.FAIL


def test_parse_requirements_follows_r(doctor, tmp_path):
    (tmp_path / "base.txt").write_text("# c\nfoo==1.0  # note\nbar[x]==2\n", encoding="utf-8")
    (tmp_path / "dev.txt").write_text("-r base.txt\nbaz==3.1\nloose>=1\n", encoding="utf-8")
    assert doctor.parse_requirements(tmp_path / "dev.txt") == {
        "foo": "1.0",
        "bar": "2",
        "baz": "3.1",
    }


def test_packages_statuses(doctor, tmp_path):
    req = tmp_path / "r.txt"
    req.write_text("foo==1.0\nbar==2.0\n", encoding="utf-8")
    ok = doctor.check_packages([req], installed={"foo": "1.0", "bar": "2.0"}.get)
    assert ok.status == doctor.OK
    differ = doctor.check_packages([req], installed={"foo": "1.0", "bar": "9"}.get)
    assert differ.status == doctor.WARN and "bar 9" in differ.detail
    missing = doctor.check_packages([req], installed={"foo": "1.0"}.get)
    assert missing.status == doctor.FAIL and "bar==2.0" in missing.detail and missing.fix


def test_studio_found_and_not_found(doctor, tmp_path, monkeypatch):
    exe = tmp_path / "bambu-studio.exe"
    exe.write_text("x")
    monkeypatch.setattr(doctor.bambu, "find_studio", lambda: exe)
    monkeypatch.setattr(doctor, "read_file_version", lambda path: "02.05.00.66")
    monkeypatch.setattr(doctor.sys, "platform", "win32")
    found = doctor.check_studio()
    assert found.status == doctor.OK and "02.05.00.66" in found.detail
    monkeypatch.setattr(doctor.sys, "platform", "linux")
    assert doctor.check_studio().status == doctor.WARN

    def missing():
        raise SystemExit("Bambu Studio not found in its usual install folder")

    monkeypatch.setattr(doctor.bambu, "find_studio", missing)
    lost = doctor.check_studio()
    assert lost.status == doctor.FAIL and "not found" in lost.detail and lost.fix
    assert doctor.check_system_profiles().status == doctor.FAIL


def test_studio_env_variable(doctor, monkeypatch):
    monkeypatch.delenv(doctor.bambu.ENV_VAR, raising=False)
    assert "unset" in doctor.check_studio_env().detail
    monkeypatch.setenv(doctor.bambu.ENV_VAR, "C:/x/bambu-studio.exe")
    assert "set: C:/x/bambu-studio.exe" in doctor.check_studio_env().detail


def test_system_profiles_count(doctor, tmp_path, monkeypatch):
    exe = tmp_path / "Bambu Studio" / "bambu-studio.exe"
    exe.parent.mkdir()
    exe.write_text("x")
    for kind in doctor.bambu.KINDS:
        write_json(exe.parent / "resources/profiles/BBL" / kind / "a.json", {"name": "a"})
    monkeypatch.setattr(doctor.bambu, "find_studio", lambda: exe)
    check = doctor.check_system_profiles()
    assert check.status == doctor.OK and "machine: 1 JSON" in check.detail
    (exe.parent / "resources/profiles/BBL/filament/a.json").unlink()
    assert doctor.check_system_profiles().status == doctor.FAIL


def test_presets_ok(doctor, tmp_path):
    folder, system = fake_profiles(tmp_path)
    checks = doctor.check_presets(folder, lambda kind: [system / kind])
    assert [c.status for c in checks] == [doctor.OK] * 3
    machine = only(checks, "machine")
    assert "inherits='Base A1'" in machine.detail and "nozzle_diameter=0.4" in machine.detail
    assert "filament_type=PLA" in only(checks, "filament").detail
    process = only(checks, "process").detail
    assert "layer_height=0.2" in process and "elefant_foot_compensation=0.15" in process


def test_presets_warn_when_not_a1(doctor, tmp_path):
    folder, system = fake_profiles(tmp_path, nozzle="0.6", model="Other Printer")
    machine = only(doctor.check_presets(folder, lambda kind: [system / kind]), "machine")
    assert machine.status == doctor.WARN


def test_presets_problems(doctor, tmp_path):
    folder, _ = fake_profiles(tmp_path)
    # no system dir: the machine preset cannot find its parent
    broken = only(doctor.check_presets(folder, lambda kind: []), "machine")
    assert broken.status == doctor.FAIL and "not found" in broken.detail
    (folder / "filament.json").unlink()
    (folder / "process.json").write_text("{nope", encoding="utf-8")
    checks = doctor.check_presets(folder, lambda kind: [])
    assert "missing" in only(checks, "filament").detail
    assert "not valid JSON" in only(checks, "process").detail


def test_bed_type(doctor, tmp_path):
    doc = tmp_path / "printer.md"
    doc.write_text("| **Build plate** | ❓ textured PEI | ❓ |\n", encoding="utf-8")
    assert doctor.check_bed_type(doc).status == doctor.WARN
    doc.write_text("| **Build plate** | Textured PEI | ✅ |\n", encoding="utf-8")
    assert doctor.check_bed_type(doc).status == doctor.OK
    assert doctor.check_bed_type(tmp_path / "none.md").status == doctor.WARN


def test_print_json(doctor, tmp_path):
    for piece in ("a", "b", "c"):
        (tmp_path / "projects" / piece).mkdir(parents=True)
    write_json(tmp_path / "projects/a/print.json", {"process": {"layer_height": "0.12"}})
    ok = doctor.check_print_json(tmp_path, ["a", "b", "c"])
    assert ok.status == doctor.OK and "1 of 3" in ok.detail
    write_json(tmp_path / "projects/b/print.json", {"process": {"bogus": "1"}})
    bad = doctor.check_print_json(tmp_path, ["a", "b", "c"])
    assert bad.status == doctor.FAIL and "b:" in bad.detail and "bogus" in bad.detail


def test_catalog_port(doctor):
    with socket.socket() as busy:
        busy.bind(("127.0.0.1", 0))
        busy.listen()
        port = busy.getsockname()[1]
        assert doctor.check_catalog_port(port).status == doctor.WARN
    assert doctor.check_catalog_port(port).status == doctor.OK
    assert isinstance(doctor.catalog_port(), int)


def test_printer_env_never_leaks_code(doctor, monkeypatch):
    for name in (doctor.IP_VAR, doctor.SERIAL_VAR, doctor.CODE_VAR):
        monkeypatch.delenv(name, raising=False)
    assert doctor.check_printer_env().status == doctor.WARN
    monkeypatch.setenv(doctor.IP_VAR, "192.168.1.50")
    monkeypatch.setenv(doctor.SERIAL_VAR, "01P00A123456789")
    monkeypatch.setenv(doctor.CODE_VAR, SECRET_CODE)
    check = doctor.check_printer_env()
    assert check.status == doctor.OK
    assert "192.168.1.50" in check.detail and "6789" in check.detail
    assert "01P00A12345" not in check.detail
    assert f"set ({len(SECRET_CODE)} characters)" in check.detail
    assert SECRET_CODE not in check.detail + check.fix


def test_printer_env_also_reads_the_secrets_file_like_send(doctor, monkeypatch):
    import light_cad.printer as printer

    for name in (doctor.IP_VAR, doctor.SERIAL_VAR, doctor.CODE_VAR):
        monkeypatch.delenv(name, raising=False)
    from_file = {
        doctor.IP_VAR: "192.168.1.60",
        doctor.SERIAL_VAR: "01P00A000004321",
        doctor.CODE_VAR: SECRET_CODE,
    }
    monkeypatch.setattr(printer, "read_secrets_file", lambda path: dict(from_file))
    check = doctor.check_printer_env()
    assert check.status == doctor.OK
    assert "192.168.1.60" in check.detail and "4321" in check.detail
    assert SECRET_CODE not in check.detail + check.fix
    monkeypatch.setenv(doctor.IP_VAR, "192.168.1.61")  # the environment wins, as in send.py
    assert "192.168.1.61" in doctor.check_printer_env().detail


def test_printer_connection_local_only(doctor):
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        listener.listen()
        port = listener.getsockname()[1]
        assert doctor.probe_port("127.0.0.1", port) == "reachable"
        ok = doctor.check_printer_connection("127.0.0.1", {port: "MQTT"})
        assert ok.status == doctor.OK
    # the listener is closed now: the same port refuses
    assert doctor.probe_port("127.0.0.1", port) == "refused"
    refused = doctor.check_printer_connection("127.0.0.1", {port: "MQTT"})
    assert refused.status == doctor.FAIL and "refused" in refused.detail
    assert doctor.check_printer_connection("").status == doctor.WARN


def test_probe_port_timeout(doctor, monkeypatch):
    def slow(*args, **kwargs):
        raise TimeoutError

    monkeypatch.setattr(doctor.socket, "create_connection", slow)
    assert doctor.probe_port("192.0.2.1", 8883) == "timeout"


def test_git_check(doctor, tmp_path):
    assert doctor.check_git(tmp_path).status == doctor.WARN  # tmp_path is not a repository
    assert doctor.check_git(ROOT).status in (doctor.OK, doctor.WARN)


@pytest.mark.skipif(sys.platform != "win32", reason="reads the Windows version resource")
def test_read_file_version_windows(doctor):
    assert doctor.read_file_version(Path(sys.executable))


def test_read_file_version_not_windows(doctor, monkeypatch):
    monkeypatch.setattr(doctor.sys, "platform", "linux")
    assert doctor.read_file_version(Path("x")) is None


def test_main_report_and_json(doctor, tmp_path, monkeypatch, capsys):
    monkeypatch.setenv(doctor.CODE_VAR, SECRET_CODE)
    monkeypatch.setenv(doctor.IP_VAR, "127.0.0.1")
    monkeypatch.setattr(doctor, "probe_port", lambda host, port, timeout=3.0: "refused")
    folder, system = fake_profiles(tmp_path)
    monkeypatch.setattr(doctor.bambu, "PROFILES", folder)
    monkeypatch.setattr(doctor, "_search_dirs", lambda kind: [system / kind])
    real_presets = doctor.check_presets
    monkeypatch.setattr(
        doctor, "check_presets", lambda: real_presets(folder, lambda k: [system / k])
    )

    code = doctor.main(["--printer"])
    out = capsys.readouterr().out
    assert code in (0, 1)
    assert SECRET_CODE not in out
    for name in (
        "Python",
        "Packages",
        "Bambu Studio",
        f"{doctor.bambu.ENV_VAR} variable",
        "System profiles",
        "Preset machine",
        "Preset process",
        "Preset filament",
        "Bed type",
        "print.json",
        "Catalog port",
        "Printer variables",
        "Printer connection",
        "Git",
    ):
        assert f"**{name}**" in out, name
    assert "**Summary**" in out and "ok" in out

    doctor.main(["--json"])
    data = json.loads(capsys.readouterr().out)
    assert data["checks"] and "Printer connection" not in {c["name"] for c in data["checks"]}
    assert SECRET_CODE not in json.dumps(data)
