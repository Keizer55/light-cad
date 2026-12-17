"""The trash bin for parts (light_cad/trash.py) and the catalog's /api/trash routes.

Everything runs in tmp_path: the real projects/, docs/ and artifacts/ are never touched.
"""

import importlib.util
import json
import threading
from datetime import UTC, datetime
from http.client import HTTPConnection
from pathlib import Path

import pytest

from light_cad import trash
from light_cad.parts import ROOT
from light_cad.trash import TrashError


def make_part(projects: Path, name: str = "demo", *, script: bool = True) -> Path:
    folder = projects / name
    (folder / "exports").mkdir(parents=True)
    (folder / "README.md").write_text(f"# {name}\n", encoding="utf-8")
    (folder / "exports" / "a.stl").write_bytes(b"solid")
    if script:
        (folder / "part.py").write_text("def build():\n    return None\n", encoding="utf-8")
    return folder


@pytest.fixture
def dirs(tmp_path):
    projects = tmp_path / "projects"
    projects.mkdir()
    return projects, tmp_path / "trash"


NOW = datetime(2026, 12, 17, 10, 30, 0, tzinfo=UTC)


def test_trash_moves_the_folder_whole_and_restore_brings_it_back(dirs):
    projects, bin_ = dirs
    folder = make_part(projects)
    entry = trash.trash_piece("demo", projects, bin_, now=NOW)
    assert entry["id"] == "demo-20261217-103000"
    assert entry["piece"] == "demo" and entry["files"] == 3
    assert not folder.exists()
    kept = bin_ / entry["id"] / "piece"
    assert (kept / "exports" / "a.stl").read_bytes() == b"solid"
    assert [item["id"] for item in trash.list_trash(bin_)] == [entry["id"]]

    assert trash.restore_piece(entry["id"], projects, bin_) == {"piece": "demo", "id": entry["id"]}
    assert (folder / "exports" / "a.stl").read_bytes() == b"solid"
    assert trash.list_trash(bin_) == []
    assert not (bin_ / entry["id"]).exists()


def test_same_second_trashes_do_not_collide(dirs):
    projects, bin_ = dirs
    ids = []
    for _ in range(3):
        make_part(projects)
        ids.append(trash.trash_piece("demo", projects, bin_, now=NOW)["id"])
    assert len(set(ids)) == 3
    assert len(trash.list_trash(bin_)) == 3


def test_a_draft_without_script_can_be_trashed(dirs):
    projects, bin_ = dirs
    make_part(projects, "draft", script=False)
    assert trash.trash_piece("draft", projects, bin_)["piece"] == "draft"


@pytest.mark.parametrize(
    "name",
    ["../x", "..", ".", "a/b", "a\\b", "", "a b", "demo.", ".git", "x" * 200, "C:", "demo/..",
     None, 3, ["demo"]],
)
def test_trash_refuses_names_that_are_not_a_plain_slug(dirs, name):
    projects, bin_ = dirs
    make_part(projects)
    (projects.parent / "x").mkdir()
    with pytest.raises(TrashError) as caught:
        trash.trash_piece(name, projects, bin_)
    assert caught.value.status in (400, 403)
    assert (projects / "demo").is_dir() and (projects.parent / "x").is_dir()
    assert not bin_.exists() or not list(bin_.iterdir())


def test_template_and_hidden_folders_are_refused(dirs):
    projects, bin_ = dirs
    make_part(projects, "_template")
    with pytest.raises(TrashError) as caught:
        trash.trash_piece("_template", projects, bin_)
    assert caught.value.status == 403
    assert (projects / "_template" / "README.md").is_file()


def test_unknown_files_and_non_part_folders_are_refused(dirs):
    projects, bin_ = dirs
    (projects / "notes").mkdir()
    (projects / "notes" / "x.txt").write_text("hi", encoding="utf-8")
    (projects / "afile").write_text("x", encoding="utf-8")
    for name, status in (("notes", 403), ("afile", 404), ("missing", 404)):
        with pytest.raises(TrashError) as caught:
            trash.trash_piece(name, projects, bin_)
        assert caught.value.status == status
    assert (projects / "notes" / "x.txt").is_file()


def test_a_link_is_not_a_part(dirs, tmp_path):
    projects, bin_ = dirs
    outside = make_part(tmp_path / "outside", "real")
    link = projects / "linked"
    try:
        link.symlink_to(outside, target_is_directory=True)
    except OSError:
        pytest.skip("symlinks not available")
    with pytest.raises(TrashError):
        trash.trash_piece("linked", projects, bin_)
    assert (outside / "README.md").is_file()


def test_restore_never_overwrites_an_existing_folder(dirs):
    projects, bin_ = dirs
    make_part(projects)
    entry = trash.trash_piece("demo", projects, bin_, now=NOW)
    newer = make_part(projects)
    (newer / "README.md").write_text("# newer\n", encoding="utf-8")
    with pytest.raises(TrashError) as caught:
        trash.restore_piece(entry["id"], projects, bin_)
    assert caught.value.status == 409
    assert (newer / "README.md").read_text(encoding="utf-8") == "# newer\n"
    assert (bin_ / entry["id"] / "piece" / "exports" / "a.stl").is_file()  # still in the trash


@pytest.mark.parametrize(
    "entry_id",
    ["../demo-20261217-103000", "demo", "demo-2026", "demo-20261217-103000/..", "", None, 5,
     "demo-20261217-103000\\..", "/etc", "x/../demo-20261217-103000"],
)
def test_restore_refuses_ids_that_are_not_entries(dirs, entry_id):
    projects, bin_ = dirs
    make_part(projects)
    trash.trash_piece("demo", projects, bin_, now=NOW)
    with pytest.raises(TrashError) as caught:
        trash.restore_piece(entry_id, projects, bin_)
    assert caught.value.status in (400, 404)
    assert not (projects / "demo").exists()


def test_restore_refuses_an_entry_whose_meta_names_another_part(dirs):
    projects, bin_ = dirs
    make_part(projects)
    entry = trash.trash_piece("demo", projects, bin_, now=NOW)
    (bin_ / entry["id"] / "meta.json").write_text(json.dumps({"piece": "other"}), encoding="utf-8")
    with pytest.raises(TrashError) as caught:
        trash.restore_piece(entry["id"], projects, bin_)
    assert caught.value.status == 422
    assert not (projects / "demo").exists()


def test_restore_of_a_missing_entry_is_404(dirs):
    projects, bin_ = dirs
    bin_.mkdir()
    with pytest.raises(TrashError) as caught:
        trash.restore_piece("demo-20261217-103000", projects, bin_)
    assert caught.value.status == 404


def test_empty_trash_removes_entries_and_only_entries(dirs):
    projects, bin_ = dirs
    make_part(projects, "one")
    make_part(projects, "two")
    trash.trash_piece("one", projects, bin_, now=NOW)
    trash.trash_piece("two", projects, bin_, now=NOW)
    (bin_ / "notes.txt").write_text("keep", encoding="utf-8")  # not an entry
    (bin_ / "stray").mkdir()
    (projects / "kept").mkdir()
    make_part(projects, "live")
    assert trash.empty_trash(bin_) == {"removed": 2}
    assert trash.list_trash(bin_) == []
    assert (bin_ / "notes.txt").is_file() and (bin_ / "stray").is_dir()
    assert (projects / "live" / "README.md").is_file()  # a live part is never touched


def test_empty_trash_removes_read_only_files(dirs):
    import os
    import stat

    projects, bin_ = dirs
    folder = make_part(projects)
    os.chmod(folder / "README.md", stat.S_IREAD)
    trash.trash_piece("demo", projects, bin_, now=NOW)
    assert trash.empty_trash(bin_) == {"removed": 1}


def test_empty_trash_does_not_follow_a_link_entry(dirs, tmp_path):
    projects, bin_ = dirs
    bin_.mkdir()
    outside = make_part(tmp_path / "outside", "real")
    try:
        (bin_ / "real-20261217-103000").symlink_to(outside, target_is_directory=True)
    except OSError:
        pytest.skip("symlinks not available")
    assert trash.empty_trash(bin_) == {"removed": 0}
    assert (outside / "README.md").is_file()


def test_no_code_path_but_empty_trash_deletes_a_part():
    source = (ROOT / "light_cad" / "trash.py").read_text(encoding="utf-8")
    assert source.count("_remove_tree(") == 3  # def, empty_trash, and the verified cross-drive move
    assert "rmtree(" in source and source.count("shutil.rmtree(") == 4


# ---- the HTTP routes ----


def _load_serve():
    path = ROOT / "scripts" / "serve_catalog.py"
    spec = importlib.util.spec_from_file_location("lc_serve_trash", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def api(tmp_path):
    serve = _load_serve()
    projects = tmp_path / "projects"
    projects.mkdir()
    bin_ = tmp_path / "trash"
    site = tmp_path / "site"
    site.mkdir()
    manifest = {
        "pieces": [{"id": "demo"}, {"id": "other"}],
        "illustrations": [{"piece": "demo"}],
        "docs": [],
    }
    (site / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    make_part(projects, "demo", script=False)  # a draft: restoring it needs no catalog rebuild
    make_part(projects, "_template")

    server = serve.make_server(
        "127.0.0.1",
        0,
        site,
        trash_piece=lambda piece, site_dir: serve.run_trash_piece(piece, site_dir, projects, bin_),
        list_trash=lambda: serve.run_list_trash(bin_),
        restore_trash=lambda entry, site_dir: serve.run_restore_trash(
            entry, site_dir, projects, bin_
        ),
        empty_trash=lambda: serve.run_empty_trash(bin_),
    )
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()

    def call(method, path, body=None, headers=None, raw=None):
        payload = raw if raw is not None else json.dumps(body).encode() if body is not None else b""
        sent = {"Origin": f"http://127.0.0.1:{port}", "Content-Type": "application/json"}
        if method == "POST":
            sent["Content-Length"] = str(len(payload))
        sent.update(headers or {})
        sent = {key: value for key, value in sent.items() if value is not None}
        connection = HTTPConnection("127.0.0.1", port, timeout=20)
        try:
            connection.request(method, path, body=payload or None, headers=sent)
            response = connection.getresponse()
            data = response.read()
            try:
                return response.status, json.loads(data)
            except ValueError:
                return response.status, None
        finally:
            connection.close()

    yield call, projects, bin_, site
    server.shutdown()
    server.server_close()
    thread.join(timeout=10)


def test_route_trash_list_restore_and_empty(api):
    call, projects, bin_, site = api
    status, data = call("POST", "/api/trash", {"piece": "demo"})
    assert status == 200 and data["trashed"]["piece"] == "demo"
    assert not (projects / "demo").exists()
    manifest = json.loads((site / "manifest.json").read_text(encoding="utf-8"))
    assert [p["id"] for p in manifest["pieces"]] == ["other"] and manifest["illustrations"] == []

    status, listing = call("GET", "/api/trash")
    assert status == 200 and [i["piece"] for i in listing["trash"]] == ["demo"]
    entry_id = listing["trash"][0]["id"]

    status, data = call("POST", "/api/trash/restore", {"id": entry_id})
    assert status == 200 and data["restored"] == "demo" and data["catalog_rebuilt"] is None
    assert (projects / "demo" / "README.md").is_file()

    call("POST", "/api/trash", {"piece": "demo"})
    assert call("POST", "/api/trash/empty", {"confirm": "yes"})[0] == 400
    assert len(trash.list_trash(bin_)) == 1
    status, data = call("POST", "/api/trash/empty", {"confirm": "empty"})
    assert status == 200 and data["removed"] == 1 and data["trash"] == []


def test_route_refuses_template_traversal_and_collision(api):
    call, projects, bin_, _ = api
    assert call("POST", "/api/trash", {"piece": "_template"})[0] == 403
    assert (projects / "_template").is_dir()
    for bad in ("../projects", "..", "demo/..", "a\\b"):
        assert call("POST", "/api/trash", {"piece": bad})[0] == 400
    assert call("POST", "/api/trash", {"piece": "nope"})[0] == 404
    assert call("POST", "/api/trash/restore", {"id": "../x-20261217-103000"})[0] == 400

    _, data = call("POST", "/api/trash", {"piece": "demo"})
    make_part(projects, "demo", script=False)
    status, answer = call("POST", "/api/trash/restore", {"id": data["trashed"]["id"]})
    assert status == 409 and "already exists" in answer["error"]
    assert (bin_ / data["trashed"]["id"] / "piece").is_dir()


def test_route_enforces_the_same_request_checks_as_the_other_writes(api):
    call, projects, _, _ = api
    body = {"piece": "demo"}
    assert call("POST", "/api/trash", body, headers={"Host": "evil.example"})[0] == 403
    assert call("POST", "/api/trash", body, headers={"Origin": "http://evil.example"})[0] == 403
    assert call("POST", "/api/trash", body, headers={"Origin": None})[0] == 403
    assert call("POST", "/api/trash", body, headers={"Sec-Fetch-Site": "cross-site"})[0] == 403
    assert call("POST", "/api/trash", body, headers={"Content-Type": "text/plain"})[0] == 415
    assert call("GET", "/api/trash", headers={"Host": "evil.example"})[0] == 403
    assert call("GET", "/api/trash", headers={"Sec-Fetch-Site": "cross-site"})[0] == 403
    assert call("POST", "/api/trash", raw=b"{nope")[0] == 400
    assert call("POST", "/api/trash", {"piece": "demo", "extra": 1})[0] == 400
    assert call("POST", "/api/trash", ["demo"])[0] == 400
    assert call("POST", "/api/trash", {"piece": ["demo"]})[0] == 400
    assert call("POST", "/api/trash/empty", {})[0] == 400
    assert (projects / "demo").is_dir()
