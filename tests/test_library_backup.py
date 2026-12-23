"""Library backup: export, inspect and restore. Everything lives in tmp_path."""

import hashlib
import http.client
import importlib.util
import io
import json
import os
import stat
import subprocess
import sys
import threading
import time
import zipfile
from pathlib import Path

import pytest

from light_cad import library_backup as lb

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = "def build():\n    return None\n"


def put(path: Path, content: str | bytes = "x") -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content.encode() if isinstance(content, str) else content)
    return path


class Library:
    def __init__(self, root: Path):
        self.root = root
        self.projects = root / "projects"
        self.versions = root / "artifacts" / "versions"
        self.tests = root / "tests"
        self.projects.mkdir(parents=True)

    @property
    def dirs(self) -> dict:
        return {
            "projects_dir": self.projects,
            "versions_dir": self.versions,
            "tests_dir": self.tests,
        }

    def export(self, **kwargs) -> bytes:
        out = io.BytesIO()
        lb.export_library(out, **self.dirs, **kwargs)
        return out.getvalue()

    def restore(self, data: bytes) -> dict:
        return lb.restore_library(io.BytesIO(data), **self.dirs)

    def inspect(self, data: bytes) -> dict:
        return lb.inspect_backup(io.BytesIO(data), **self.dirs)

    def snapshot(self) -> dict:
        """Every path under the library: file bytes and mtime, or None for a folder."""
        return {
            p.relative_to(self.root).as_posix(): (
                (p.read_bytes(), p.stat().st_mtime_ns) if p.is_file() else None
            )
            for p in self.root.rglob("*")
        }

    def contents(self) -> dict:
        return {name: value[0] for name, value in self.snapshot().items() if value is not None}


def fill(library: Library) -> Library:
    p = library.projects
    put(p / "_template" / "part.py", SCRIPT)
    put(p / "bracket-a" / "part.py", SCRIPT)
    put(p / "bracket-a" / "README.md", "# Bracket\r\n")
    put(p / "bracket-a" / "modelos" / "modelo-1.stl", bytes(range(256)) * 9000)
    put(p / "bracket-a" / "exports" / "bracket.stl", "solid")
    put(p / "bracket-a" / "exports" / ".gitkeep", "")
    put(p / "bracket-a" / ".harmless-note", "hidden")
    put(p / "bracket-a" / ".harmless-dir" / "note.txt", "hidden")
    put(p / "bracket-a" / "__pycache__" / "part.cpython.pyc", "c")
    put(p / "bracket-a" / "loose.pyc", "c")
    put(p / "idea" / "README.md", "a draft")
    put(p / "kit" / "project.json", json.dumps({"name": "Kit"}))
    put(p / "kit" / "small" / "variant.json", json.dumps({"template": "bracket-a"}))
    put(p / "kit" / "own" / "part.py", SCRIPT)
    put(library.versions / "bracket-a" / "v0001-20261223-100000" / "files" / "part.py", SCRIPT)
    put(library.versions / "bracket-a" / "state.json", '{"next_rev": 2}')
    put(library.versions / "kit__small" / "state.json", "{}")
    put(library.versions / "gone" / "state.json", "{}")
    put(library.tests / "test_bracket_a.py", "def test_a():\n    pass\n")
    put(library.tests / "test_kit_own.py", "")
    put(library.tests / "test_unrelated.py", "")
    return library


@pytest.fixture
def source(tmp_path):
    return fill(Library(tmp_path / "source"))


@pytest.fixture
def empty(tmp_path):
    return Library(tmp_path / "empty")


def names(data: bytes) -> set[str]:
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        return set(archive.namelist())


def manifest_of(data: bytes) -> dict:
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        return json.loads(archive.read("backup.json"))


def actions(plan: dict) -> dict:
    return {item["name"]: (item["action"], item["target"]) for item in plan["folders"]}


def test_export_contents_and_manifest(source, tmp_path):
    data = source.export()
    assert names(data) == {
        "backup.json",
        "projects/bracket-a/part.py",
        "projects/bracket-a/README.md",
        "projects/bracket-a/modelos/modelo-1.stl",
        "projects/idea/README.md",
        "projects/kit/project.json",
        "projects/kit/small/variant.json",
        "projects/kit/own/part.py",
        "versions/bracket-a/v0001-20261223-100000/files/part.py",
        "versions/bracket-a/state.json",
        "versions/kit__small/state.json",
        "tests/test_bracket_a.py",
        "tests/test_kit_own.py",
    }
    manifest = manifest_of(data)
    assert manifest["schema"] == "light-cad/library-backup@1"
    assert manifest["created_at"].endswith("+00:00")
    assert manifest["folders"] == [
        {"name": "bracket-a", "kind": "part"},
        {"name": "idea", "kind": "draft"},
        {"name": "kit", "kind": "project"},
    ]
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        for item in manifest["files"]:
            content = archive.read(item["path"])
            assert (item["size"], item["sha256"]) == (
                len(content),
                hashlib.sha256(content).hexdigest(),
            )
    assert str(tmp_path).encode() not in json.dumps(manifest).encode()
    assert "projects/bracket-a/exports/bracket.stl" in names(source.export(exports=True))


def test_export_to_a_path_leaves_nothing_on_failure(source, tmp_path, monkeypatch):
    out = tmp_path / "out" / "library.zip"
    monkeypatch.setattr(lb, "MAX_FILE_BYTES", 10)
    with pytest.raises(lb.BackupError) as refused_export:
        lb.export_library(out, **source.dirs)
    assert refused_export.value.status == 413
    assert list(out.parent.iterdir()) == []


@pytest.mark.parametrize("exports", [False, True])
def test_round_trip_is_byte_identical(source, empty, exports):
    plan = empty.restore(source.export(exports=exports))
    assert {a for a, _ in actions(plan).values()} == {"restored"}
    left_out = ("_template", ".harmless", "pycache", ".pyc", ".gitkeep", "gone", "unrelated")
    expected = {
        name: content
        for name, content in source.contents().items()
        if not any(skip in name for skip in left_out) and (exports or "/exports/" not in name)
    }
    assert empty.contents() == expected
    assert not list(empty.root.rglob(".restore-*"))


def test_restore_over_the_same_library_changes_nothing(source):
    data = source.export()
    before = source.snapshot()
    plan = source.restore(data)
    assert {a for a, _ in actions(plan).values()} == {"unchanged"}
    assert plan["versions"] == plan["tests"] == plan["skipped"] == []
    assert source.snapshot() == before


def test_changed_part_is_restored_as_a_copy(source):
    data = source.export()
    put(source.projects / "bracket-a" / "part.py", SCRIPT + "# newer\n")
    put(source.projects / "bracket-a-restored" / "README.md", "taken")
    before = source.contents()
    plan = source.restore(data)
    assert actions(plan)["bracket-a"] == ("renamed", "bracket-a-restored-2")
    assert actions(plan)["kit"] == ("unchanged", "kit")
    after = source.contents()
    assert all(after[name] == content for name, content in before.items())
    assert after["projects/bracket-a-restored-2/part.py"] == SCRIPT.encode()
    skipped = {item["path"] for item in plan["skipped"]}
    assert skipped == {"versions/bracket-a", "tests/test_bracket_a.py"}


def test_renamed_template_is_followed_by_restored_variants(source):
    data = source.export()
    put(source.projects / "bracket-a" / "part.py", SCRIPT + "# newer\n")
    put(source.projects / "kit" / "project.json", "{}")
    original = (source.projects / "kit" / "small" / "variant.json").read_bytes()
    plan = source.restore(data)
    assert actions(plan)["kit"] == ("renamed", "kit-restored")
    copy = source.projects / "kit-restored" / "small" / "variant.json"
    assert json.loads(copy.read_text(encoding="utf-8"))["template"] == "bracket-a-restored"
    assert (source.projects / "kit" / "small" / "variant.json").read_bytes() == original


def test_existing_folder_in_another_case(source, tmp_path):
    data = source.export()
    other = Library(tmp_path / "other")
    put(other.projects / "IDEA" / "README.md", "a draft")
    assert actions(other.inspect(data))["idea"] == ("unchanged", "IDEA")
    put(other.projects / "IDEA" / "README.md", "different")
    assert actions(other.inspect(data))["idea"] == ("renamed", "idea-restored")


def test_existing_versions_and_tests_are_kept(source, empty):
    data = source.export()
    put(empty.versions / "bracket-a" / "state.json", "mine")
    put(empty.tests / "test_kit_own.py", "mine")
    plan = empty.restore(data)
    assert {item["path"] for item in plan["skipped"]} == {
        "versions/bracket-a",
        "tests/test_kit_own.py",
    }
    assert (empty.versions / "bracket-a" / "state.json").read_text() == "mine"
    assert (empty.tests / "test_kit_own.py").read_text() == "mine"
    assert (empty.versions / "kit__small" / "state.json").is_file()


def test_inspect_writes_nothing(source, empty):
    data = source.export()
    before = empty.snapshot()
    plan = empty.inspect(data)
    assert plan["tests"] == ["test_bracket_a.py", "test_kit_own.py"]
    assert empty.snapshot() == before


def test_restoring_never_runs_a_script(tmp_path, empty):
    marker = tmp_path / "ran"
    library = Library(tmp_path / "bad")
    put(library.projects / "trap" / "part.py", f"open({str(marker)!r}, 'w')\n" + SCRIPT)
    put(library.tests / "test_trap.py", f"open({str(marker)!r}, 'w')\n")
    data = library.export()
    empty.inspect(data)
    empty.restore(data)
    assert not marker.exists()


def test_no_build123d_and_no_third_party():
    code = (
        "import sys, light_cad.library_backup;"
        "print([m for m in ('build123d', 'numpy', 'PIL') if m in sys.modules])"
    )
    done = subprocess.run(
        [sys.executable, "-c", code], capture_output=True, text=True, cwd=ROOT, check=True
    )
    assert done.stdout.strip() == "[]"


def test_reserved_names_cover_the_draft_form():
    pytest.importorskip("PIL")
    from light_cad.newpiece import WINDOWS_RESERVED

    assert WINDOWS_RESERVED <= lb.WINDOWS_RESERVED


# ---- refusals ----


def build_zip(files: dict, *, mutate=None, extra=()) -> bytes:
    """A backup ZIP made by hand; `extra` are (name, bytes) not in the manifest."""
    folders = sorted({n.split("/")[1] for n in files if n.startswith("projects/")})
    manifest = {
        "schema": lb.SCHEMA,
        "created_at": "2026-12-23T00:00:00+00:00",
        "light_cad": "0",
        "exports": False,
        "folders": [{"name": name, "kind": "part"} for name in folders],
        "files": [
            {"path": n, "size": len(c), "sha256": hashlib.sha256(c).hexdigest()}
            for n, c in files.items()
        ],
    }
    if mutate:
        mutate(manifest)
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as archive:
        for name, content in [*files.items(), *extra]:
            archive.writestr(name, content)
        archive.writestr("backup.json", json.dumps(manifest))
    return out.getvalue()


GOOD = {"projects/ok/part.py": b"data"}


def refused(library: Library, data: bytes, status: int | None = None) -> None:
    before = library.snapshot()
    for call in (library.inspect, library.restore):
        with pytest.raises(lb.BackupError) as error:
            call(data)
        if status:
            assert error.value.status == status
    assert library.snapshot() == before


def test_the_hand_made_zip_is_valid(empty):
    assert actions(empty.restore(build_zip(GOOD))) == {"ok": ("restored", "ok")}


@pytest.mark.parametrize(
    "name",
    [
        "/projects/ok/x",
        "projects/ok/../../x",
        "projects/ok//x",
        "projects/ok/C:/x",
        "projects/ok/a:stream",
        "projects/ok/a\x01b",
        "projects/ok/a*b",
        "projects/ok/CON",
        "projects/ok/nul.txt",
        "projects/ok/com1 .py",
        "projects/ok/.harmless",
        "projects/.hidden/x",
        "projects/ok/dot.",
        "projects/ok/space ",
        "projects/ok/__pycache__/x",
        "projects/ok/x.pyc",
        "projects/ok/",
        "projects/x",
        "projects/_template/part.py",
        "projects/_Template/part.py",
        "other/x",
        "x",
        "tests/conftest.py",
        "tests/sub/test_ok.py",
        "tests/test_nobody.py",
        "versions/nobody/state.json",
    ],
)
def test_refused_names(empty, name):
    refused(empty, build_zip({**GOOD, name: b"1"}))


def test_refused_backslash(empty):
    # zipfile would turn it into "/" when writing on Windows: patch the bytes
    data = build_zip({**GOOD, "projects/ok/a~b": b"1"}).replace(b"ok/a~b", b"ok/a\\b")
    refused(empty, data)


@pytest.mark.parametrize(
    "files",
    [
        {"projects/ok/A": b"1", "projects/ok/a": b"1"},
        {"projects/ok/d/x": b"1", "projects/ok/D/y": b"1"},
        {"projects/ok/d": b"1", "projects/ok/d/y": b"1"},
        {"projects/ok/x": b"1", "projects/OK/y": b"1"},
    ],
)
def test_refused_clashing_names(empty, files):
    refused(empty, build_zip(files))


def test_refused_duplicate_entry(empty):
    with pytest.warns(UserWarning):
        data = build_zip(GOOD, extra=[("projects/ok/part.py", b"data")])
    refused(empty, data)


@pytest.mark.parametrize("mode", [stat.S_IFLNK, stat.S_IFIFO])
def test_refused_links(empty, mode):
    info = zipfile.ZipInfo("projects/ok/part.py")
    info.external_attr = (mode | 0o777) << 16
    out = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(build_zip(GOOD))) as old, zipfile.ZipFile(out, "w") as new:
        new.writestr(info, b"data")
        new.writestr("backup.json", old.read("backup.json"))
    refused(empty, out.getvalue())


def test_refused_encrypted(empty):
    data = bytearray(build_zip(GOOD))
    data[6] |= 1  # local header flags of the first entry
    data[data.index(b"PK\x01\x02") + 8] |= 1  # and in the central directory
    refused(empty, bytes(data))


@pytest.mark.parametrize(
    "mutate",
    [
        lambda m: m.update(schema="other"),
        lambda m: m.pop("exports"),
        lambda m: m["files"].clear(),  # an extra file
        lambda m: m["files"].append({"path": "projects/ok/gone", "size": 1, "sha256": "0" * 64}),
        lambda m: m["files"].append(dict(m["files"][0])),
        lambda m: m["files"][0].update(sha256="0" * 64),
        lambda m: m["files"][0].update(size=3),
        lambda m: m["files"][0].update(size="4"),
        lambda m: m["folders"].clear(),
        lambda m: m["folders"][0].update(kind="other"),
    ],
)
def test_refused_manifest(empty, mutate):
    refused(empty, build_zip(GOOD, mutate=mutate))


def test_refused_damaged(empty):
    refused(empty, b"not a zip")
    refused(empty, build_zip(GOOD)[:-30])
    refused(empty, build_zip(GOOD).replace(b"data", b"dato", 1))  # CRC
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as archive:
        archive.writestr("projects/ok/part.py", b"data")
    refused(empty, out.getvalue())  # no backup.json


@pytest.mark.parametrize(
    "limit, value",
    [
        ("MAX_ENTRIES", 1),
        ("MAX_FILE_BYTES", 3),
        ("MAX_TOTAL_BYTES", 3),
        ("MAX_DIRECTORY_BYTES", 10),
        ("MAX_MANIFEST_BYTES", 10),
    ],
)
def test_refused_over_the_limits(empty, monkeypatch, limit, value):
    data = build_zip(GOOD)
    monkeypatch.setattr(lb, limit, value)
    refused(empty, data, 413)


def test_refused_when_the_declared_size_lies(empty, monkeypatch):
    data = bytearray(build_zip({"projects/ok/part.py": b"d" * 5000}))
    at = data.index(b"PK\x01\x02")
    data[at + 24 : at + 28] = (1).to_bytes(4, "little")  # says 1 byte
    monkeypatch.setattr(lb, "MAX_FILE_BYTES", 1000)
    refused(empty, bytes(data))


@pytest.mark.parametrize("step", ["second rename", "test copy"])
def test_a_failure_half_way_leaves_no_trace(source, empty, monkeypatch, step):
    data = source.export()
    if step == "second rename":
        real, calls = os.rename, []

        def failing(a, b):
            calls.append(b)
            if len(calls) == 2:
                raise OSError("disk trouble")
            real(a, b)

        monkeypatch.setattr(lb.os, "rename", failing)
    else:

        def failing_copy(*args):
            raise OSError("disk trouble")

        monkeypatch.setattr(lb.shutil, "copyfileobj", failing_copy)
    before = empty.snapshot()
    with pytest.raises(lb.BackupError) as error:
        empty.restore(data)
    assert error.value.status == 500
    assert empty.snapshot() == before


# ---- command line ----


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_command_line(source, empty, tmp_path, monkeypatch, capsys):
    cli = _load("lc_backup_cli", ROOT / "scripts" / "library_backup.py")

    def pointed_at(function, library):
        return lambda *args, **kwargs: function(*args, **library.dirs, **kwargs)

    monkeypatch.setattr(cli, "export_library", pointed_at(lb.export_library, source))
    monkeypatch.setattr(cli, "inspect_backup", pointed_at(lb.inspect_backup, empty))
    monkeypatch.setattr(cli, "restore_library", pointed_at(lb.restore_library, empty))
    out = tmp_path / "b.zip"
    assert cli.main(["export", "--out", str(out)]) == 0
    assert cli.main(["export", "--out", str(out)]) == 1  # never overwrites
    assert cli.main(["restore", str(out)]) == 0
    assert "Nothing was written" in capsys.readouterr().out
    assert list(empty.projects.iterdir()) == []
    assert cli.main(["restore", str(out), "--yes"]) == 0
    assert (empty.projects / "idea" / "README.md").is_file()
    assert cli.main(["inspect", str(out)]) == 0
    assert cli.main(["inspect", str(tmp_path / "missing.zip")]) == 1
    assert cli.default_target(tmp_path).name.startswith("light-cad-library-")


# ---- HTTP ----


@pytest.fixture
def server(source, empty, tmp_path):
    serve = _load("lc_serve_backup", ROOT / "scripts" / "serve_catalog.py")
    site = tmp_path / "site"
    site.mkdir()
    srv = serve.make_server(
        "127.0.0.1",
        0,
        site,
        export_library=lambda target, exports: serve.run_export_library(
            target, exports, **source.dirs
        ),
        inspect_backup=lambda path: serve.run_inspect_backup(path, **empty.dirs),
        restore_library=lambda path: serve.run_restore_library(path, **empty.dirs),
    )
    thread = threading.Thread(target=srv.serve_forever, daemon=True)
    thread.start()
    srv.module = serve
    yield srv
    srv.shutdown()
    srv.server_close()


def post(srv, path, body, content_type, headers=None):
    port = srv.server_address[1]
    sent = {
        "Host": f"127.0.0.1:{port}",
        "Origin": f"http://127.0.0.1:{port}",
        "Content-Type": content_type,
        "Content-Length": str(len(body)),
        **(headers or {}),
    }
    connection = http.client.HTTPConnection("127.0.0.1", port, timeout=20)
    try:
        connection.putrequest("POST", path, skip_host=True)
        for key, value in sent.items():
            if value is not None:
                connection.putheader(key, value)
        connection.endheaders(body or None)
        response = connection.getresponse()
        return response.status, dict(response.getheaders()), response.read()
    finally:
        connection.close()


def test_http_export_inspect_restore(server, empty, tmp_path, monkeypatch):
    scratch = tmp_path / "scratch"
    scratch.mkdir()
    monkeypatch.setattr(server.module.tempfile, "tempdir", str(scratch))
    status, headers, data = post(
        server, "/api/library/export", b'{"exports": false}', "application/json"
    )
    assert status == 200
    assert headers["Content-Type"] == "application/zip"
    assert headers["Content-Disposition"].startswith('attachment; filename="light-cad-library-')
    assert "projects/idea/README.md" in names(data)
    status, _, body = post(server, "/api/library/inspect", data, "application/zip")
    assert status == 200 and {f["action"] for f in json.loads(body)["folders"]} == {"restored"}
    assert list(empty.projects.iterdir()) == []
    status, _, _ = post(server, "/api/library/restore", data, "application/zip")
    assert status == 200 and (empty.projects / "idea" / "README.md").is_file()
    status, _, body = post(server, "/api/library/restore", b"junk", "application/zip")
    assert status == 400 and "error" in json.loads(body)
    for _ in range(100):  # the export's file goes right after its last byte is sent
        if not list(scratch.iterdir()):
            break
        time.sleep(0.05)
    assert list(scratch.iterdir()) == []  # temporary files are always deleted


ROUTES = [
    ("/api/library/export", "application/json"),
    ("/api/library/inspect", "application/zip"),
    ("/api/library/restore", "application/zip"),
]


@pytest.mark.parametrize("path, content_type", ROUTES)
def test_http_checks(server, empty, path, content_type):
    before = empty.snapshot()
    for headers, expected in (
        ({"Host": "evil.example"}, 403),
        ({"Origin": "http://evil.example"}, 403),
        ({"Origin": None}, 403),
        ({"Sec-Fetch-Site": "cross-site"}, 403),
        ({"Content-Type": "text/plain"}, 415),
        ({"Content-Length": str(600 * 2**20)}, 413),
        ({"Content-Length": None}, 411),
    ):
        status, _, _ = post(server, path, b"", content_type, headers)
        assert status == expected, headers
    body = b'{"exports": false}' if content_type == "application/json" else build_zip(GOOD)
    with server.regen_lock:
        assert post(server, path, body, content_type)[0] == 429
    assert empty.snapshot() == before


@pytest.mark.parametrize("body", [b"{}", b'{"exports": 1}', b'{"exports": true, "x": 1}', b"["])
def test_http_export_body(server, body):
    assert post(server, "/api/library/export", body, "application/json")[0] == 400
