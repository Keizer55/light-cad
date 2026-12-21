"""Local version tracking: snapshots, diffs, pruning, restore, preview worker, CLI, and API.

Everything runs against tmp_path; real projects/ and artifacts/versions/ are never modified.
"""

import importlib.util
import json
import subprocess
import sys
import threading
from http.client import HTTPConnection
from pathlib import Path

import pytest

from light_cad import versions
from light_cad.parts import ROOT

PIECE = "calibration-fit"


def _load_script(name: str):
    path = ROOT / "scripts" / f"{name}.py"
    spec = importlib.util.spec_from_file_location(f"lc_{name}", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _make_part(
    projects_dir: Path,
    piece: str = "demo-part",
    *,
    width: float = 20.0,
    script_name: str = "part.py",
    print_json: dict | None = None,
    readme: str = "# Demo\n",
) -> Path:
    folder = projects_dir / piece
    folder.mkdir(parents=True, exist_ok=True)
    (folder / script_name).write_text(
        f"WIDTH = {width}  # mm, part width\n"
        "def build():\n"
        "    return WIDTH\n",
        encoding="utf-8",
    )
    (folder / "README.md").write_text(readme, encoding="utf-8")
    if print_json is not None:
        (folder / "print.json").write_text(json.dumps(print_json), encoding="utf-8")
    return folder


@pytest.fixture
def temp_env(tmp_path: Path) -> tuple[Path, Path]:
    projects = tmp_path / "projects"
    versions_dir = tmp_path / "versions"
    projects.mkdir()
    versions_dir.mkdir()
    return projects, versions_dir


# ---------- core snapshot engine ----------


def test_record_dedup_and_readme_exclusion(temp_env):
    projects, versions_dir = temp_env
    folder = _make_part(projects, width=10.0)

    first = versions.record_snapshot(
        "demo-part",
        source="catalog",
        projects_dir=projects,
        versions_dir=versions_dir,
    )
    assert first["created"] is True
    assert first["rev"] == 1
    assert first["params"] == {"WIDTH": 10.0}
    assert first["param_units"] == {"WIDTH": "mm"}

    # Identical model does not create a duplicate snapshot.
    again = versions.record_snapshot(
        "demo-part",
        source="export",
        projects_dir=projects,
        versions_dir=versions_dir,
    )
    assert again["created"] is False
    assert again["id"] == first["id"]

    # README-only edit does not change model_hash.
    (folder / "README.md").write_text("# Demo\n\nUpdated print log.\n", encoding="utf-8")
    readme_only = versions.record_snapshot(
        "demo-part",
        source="slice",
        projects_dir=projects,
        versions_dir=versions_dir,
    )
    assert readme_only["created"] is False

    # Parameter or print.json change creates v2 with param_changes.
    _make_part(projects, width=14.5, print_json={"process": {"wall_loops": 4}})
    second = versions.record_snapshot(
        "demo-part",
        source="export",
        projects_dir=projects,
        versions_dir=versions_dir,
    )
    assert second["created"] is True
    assert second["rev"] == 2

    listed = versions.list_versions("demo-part", versions_dir=versions_dir, projects_dir=projects)
    assert [v["rev"] for v in listed] == [2, 1]
    assert listed[0]["is_current"] is True
    assert listed[1]["is_current"] is False
    assert listed[0]["param_changes"] == [
        {"name": "WIDTH", "before": 10.0, "after": 14.5, "unit": "mm"}
    ]


def test_manual_save_updates_metadata_and_force_creates_new(temp_env):
    projects, versions_dir = temp_env
    _make_part(projects, width=10.0)

    v1 = versions.record_snapshot(
        "demo-part", source="catalog", projects_dir=projects, versions_dir=versions_dir
    )
    updated = versions.record_snapshot(
        "demo-part",
        source="manual",
        note="Printed OK",
        pinned=True,
        projects_dir=projects,
        versions_dir=versions_dir,
    )
    assert updated["created"] is False
    assert updated["updated"] is True
    assert updated["id"] == v1["id"]
    assert updated["note"] == "Printed OK"
    assert updated["pinned"] is True

    forced = versions.record_snapshot(
        "demo-part",
        source="manual",
        note="Forced copy",
        force=True,
        projects_dir=projects,
        versions_dir=versions_dir,
    )
    assert forced["created"] is True
    assert forced["rev"] == 2


def test_prune_preserves_pinned_and_keeps_monotonic_rev(temp_env):
    projects, versions_dir = temp_env
    for idx in range(1, 7):
        _make_part(projects, width=10.0 + idx)
        versions.record_snapshot(
            "demo-part",
            source="export",
            pinned=(idx == 1),
            keep=2,
            projects_dir=projects,
            versions_dir=versions_dir,
        )

    remaining = versions.list_versions(
        "demo-part", versions_dir=versions_dir, projects_dir=projects
    )
    # Pinned v1 + newest 2 unpinned (v6, v5)
    assert [v["rev"] for v in remaining] == [6, 5, 1]

    _make_part(projects, width=99.0)
    v7 = versions.record_snapshot(
        "demo-part", source="export", keep=2, projects_dir=projects, versions_dir=versions_dir
    )
    assert v7["rev"] == 7


def test_diff_and_restore_with_backup_and_script_rename(temp_env):
    projects, versions_dir = temp_env
    folder = _make_part(projects, width=12.0, script_name="old.py", readme="# Original\n")
    v1 = versions.record_snapshot(
        "demo-part", source="manual", projects_dir=projects, versions_dir=versions_dir
    )

    # Rename script, change width, add print.json, edit README
    (folder / "old.py").unlink()
    _make_part(
        projects,
        width=25.0,
        script_name="new.py",
        print_json={"process": {"wall_loops": 3}},
        readme="# Edited log\n",
    )

    diff = versions.diff_versions(
        "demo-part", v1["id"], None, projects_dir=projects, versions_dir=versions_dir
    )
    assert diff["params"] == [{"name": "WIDTH", "before": 12.0, "after": 25.0, "unit": "mm"}]
    assert "old.py" in diff["files"] and "new.py" in diff["files"]

    res = versions.restore_version(
        "demo-part",
        v1["id"],
        include_readme=False,
        backup=True,
        projects_dir=projects,
        versions_dir=versions_dir,
    )
    assert res["restored"] == v1["id"]
    assert res["backup_id"] is not None
    assert (folder / "old.py").is_file()
    assert not (folder / "new.py").exists()
    assert not (folder / "print.json").exists()
    assert (folder / "README.md").read_text(encoding="utf-8") == "# Edited log\n"

    # Restoring the backup brings back new.py and print.json; include_readme restores README too
    versions.restore_version(
        "demo-part",
        res["backup_id"],
        include_readme=True,
        backup=False,
        projects_dir=projects,
        versions_dir=versions_dir,
    )
    assert (folder / "new.py").is_file()
    assert (folder / "print.json").is_file()
    assert not (folder / "old.py").exists()


@pytest.mark.parametrize(
    "bad_piece", ["", "_template", "../evil", "a/b/c", "a/_hidden", "a\\b", ".hidden"]
)
def test_rejects_unsafe_piece_names(temp_env, bad_piece):
    projects, versions_dir = temp_env
    with pytest.raises(ValueError):
        versions.list_versions(bad_piece, versions_dir=versions_dir, projects_dir=projects)


@pytest.mark.parametrize("bad_vid", ["", "../etc", "v1", "v0001-bad"])
def test_rejects_unsafe_version_ids(temp_env, bad_vid):
    _, versions_dir = temp_env
    with pytest.raises(ValueError):
        versions.get_version("demo-part", bad_vid, versions_dir=versions_dir)


# ---------- preview worker, catalog update, export isolation ----------


def test_version_preview_worker_exports_glb_stl_step(tmp_path):
    pytest.importorskip("build123d")
    versions_dir = tmp_path / "versions"
    snap = versions.record_snapshot(PIECE, source="manual", versions_dir=versions_dir)

    out = tmp_path / "preview_out"
    done = subprocess.run(
        [
            sys.executable,
            "-I",
            str(ROOT / "scripts" / "version_preview.py"),
            "--out",
            str(out),
            "--versions-dir",
            str(versions_dir),
        ],
        input=json.dumps({"piece": PIECE, "version_id": snap["id"]}),
        capture_output=True,
        text=True,
        encoding="utf-8",
        cwd=ROOT,
        timeout=60,
    )
    assert done.returncode == 0, done.stderr
    result = json.loads((out / "result.json").read_text(encoding="utf-8"))
    assert result["version_id"] == snap["id"]
    assert (out / result["blocks"][0]["glb"]).read_bytes()[:4] == b"glTF"
    names = {item["name"] for item in result["downloads"]}
    assert names == {f"{PIECE}-{snap['id']}.stl", f"{PIECE}-{snap['id']}.step"}
    for item in result["downloads"]:
        assert (out / item["path"]).stat().st_size > 0


def test_rebuild_piece_in_site_preserves_other_pieces(tmp_path):
    pytest.importorskip("build123d")
    build_catalog = _load_script("build_catalog")
    site = tmp_path / "site"
    site.mkdir()
    (site / "manifest.json").write_text(
        json.dumps(
            {
                "generated": "2026-01-01",
                "pieces": [{"id": "other-piece", "title": "Other"}],
                "illustrations": [],
                "docs": [],
            }
        ),
        encoding="utf-8",
    )
    versions_dir = tmp_path / "versions"
    versions.record_snapshot(PIECE, source="manual", versions_dir=versions_dir)
    entry = build_catalog.rebuild_piece_in_site(
        PIECE, site, versions_dir=versions_dir, snapshot=False
    )
    assert entry["versions_count"] == 1
    manifest = json.loads((site / "manifest.json").read_text(encoding="utf-8"))
    ids = [p["id"] for p in manifest["pieces"]]
    assert ids == [PIECE, "other-piece"]


def test_export_all_outside_projects_does_not_snapshot_real_versions(tmp_path):
    build123d = pytest.importorskip("build123d")
    from light_cad.export import export_all

    real_versions = versions.VERSIONS_DIR
    before = sorted(p.name for p in real_versions.iterdir()) if real_versions.exists() else []
    script = tmp_path / "custom_part.py"
    script.write_text("# test\n", encoding="utf-8")
    export_all(build123d.Box(5, 5, 5), str(script), "custom")
    after = sorted(p.name for p in real_versions.iterdir()) if real_versions.exists() else []
    assert after == before


# ---------- catalog server HTTP API ----------


@pytest.fixture
def version_server(tmp_path):
    serve = _load_script("serve_catalog")
    projects = tmp_path / "projects"
    versions_dir = tmp_path / "versions"
    site = tmp_path / "site"
    site.mkdir()
    (site / "index.html").write_text("<!doctype html>", encoding="utf-8")
    _make_part(projects, PIECE, width=8.0)

    def _list(piece):
        return serve.run_list_versions(piece, versions_dir=versions_dir, projects_dir=projects)

    def _save(piece, note, pinned):
        return serve.run_save_version(
            piece, note=note, pinned=pinned, versions_dir=versions_dir, projects_dir=projects
        )

    def _update(piece, version_id, note, pinned):
        return serve.run_update_version(
            piece,
            version_id,
            note=note,
            pinned=pinned,
            versions_dir=versions_dir,
            projects_dir=projects,
        )

    def _diff(piece, version_id, against):
        return serve.run_diff_version(
            piece, version_id, against, versions_dir=versions_dir, projects_dir=projects
        )

    def _preview(piece, version_id, cache_dir):
        out = cache_dir / piece / version_id
        out.mkdir(parents=True, exist_ok=True)
        (out / "part.glb").write_bytes(b"glTF")
        return {
            "piece": piece,
            "version_id": version_id,
            "blocks": [{"name": "part", "glb": f"versions/{piece}/{version_id}/part.glb"}],
            "downloads": [],
        }

    def _restore(piece, version_id, include_readme, site_dir):
        res = versions.restore_version(
            piece,
            version_id,
            include_readme=include_readme,
            backup=True,
            projects_dir=projects,
            versions_dir=versions_dir,
        )
        return {
            "restored": res["restored"],
            "backup_id": res["backup_id"],
            "files": res["files"],
            **_list(piece),
        }

    server = serve.make_server(
        "127.0.0.1",
        0,
        site,
        list_versions=_list,
        save_version=_save,
        update_version=_update,
        diff_version=_diff,
        preview_version=_preview,
        restore_version=_restore,
    )
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield server, server.server_address[1], projects, versions_dir
    server.shutdown()
    server.server_close()


def _request(
    port: int,
    method: str,
    path: str,
    body: dict | None = None,
    headers: dict | None = None,
):
    conn = HTTPConnection("127.0.0.1", port, timeout=5)
    own = f"http://127.0.0.1:{port}"
    req_headers = {"Host": f"127.0.0.1:{port}"}
    payload = None
    if method == "POST":
        req_headers.update(
            {
                "Origin": own,
                "Sec-Fetch-Site": "same-origin",
                "Content-Type": "application/json",
            }
        )
        payload = json.dumps(body if body is not None else {})
    if headers:
        req_headers.update(headers)
    conn.request(method, path, body=payload, headers=req_headers)
    resp = conn.getresponse()
    raw = resp.read().decode("utf-8")
    conn.close()
    return resp.status, json.loads(raw)


def test_version_api_crud_and_security(version_server):
    server, port, projects, _ = version_server

    # Empty list
    status, data = _request(port, "GET", f"/api/versions?piece={PIECE}")
    assert status == 200 and data["versions"] == []

    # Save v1
    status, data = _request(
        port, "POST", "/api/versions/save", {"piece": PIECE, "note": "v1 base", "pinned": False}
    )
    assert status == 200 and data["version"]["created"] is True
    v1_id = data["version"]["id"]

    # Pin v1
    status, data = _request(
        port, "POST", "/api/versions/update", {"piece": PIECE, "version_id": v1_id, "pinned": True}
    )
    assert status == 200 and data["version"]["pinned"] is True

    # Modify source and check diff + preview + restore
    _make_part(projects, PIECE, width=15.0)
    status, diff = _request(
        port, "POST", "/api/versions/diff", {"piece": PIECE, "version_id": v1_id}
    )
    assert status == 200 and diff["params"][0]["after"] == 15.0

    status, prev = _request(
        port, "POST", "/api/versions/preview", {"piece": PIECE, "version_id": v1_id}
    )
    assert status == 200 and prev["blocks"][0]["glb"].endswith("part.glb")

    status, rest = _request(
        port,
        "POST",
        "/api/versions/restore",
        {"piece": PIECE, "version_id": v1_id, "include_readme": False},
    )
    assert status == 200 and rest["restored"] == v1_id and rest["backup_id"] is not None

    # Security checks
    assert (
        _request(port, "GET", f"/api/versions?piece={PIECE}", headers={"Host": "evil.example"})[0]
        == 403
    )
    assert (
        _request(
            port,
            "GET",
            f"/api/versions?piece={PIECE}",
            headers={"Sec-Fetch-Site": "cross-site"},
        )[0]
        == 403
    )
    assert _request(port, "GET", "/api/versions")[0] == 400
    assert _request(port, "GET", "/api/versions?piece=missing-piece")[0] == 404
    assert (
        _request(
            port,
            "POST",
            "/api/versions/save",
            {"piece": PIECE},
            headers={"Origin": "http://evil.example"},
        )[0]
        == 403
    )
    assert (
        _request(
            port,
            "POST",
            "/api/versions/save",
            {"piece": PIECE},
            headers={"Content-Type": "text/plain"},
        )[0]
        == 415
    )
    assert (
        _request(port, "POST", "/api/versions/preview", {"piece": PIECE, "version_id": "../etc"})[
            0
        ]
        == 400
    )
    assert _request(port, "POST", "/api/versions/save", {"piece": "missing-piece"})[0] == 404

    # Lock contention -> 429
    assert server.regen_lock.acquire(blocking=False)
    try:
        status, _ = _request(port, "POST", "/api/versions/save", {"piece": PIECE})
        assert status == 429
    finally:
        server.regen_lock.release()


# ---------- CLI ----------


def test_versions_cli_workflow(temp_env, capsys):
    projects, versions_dir = temp_env
    cli = _load_script("versions")
    _make_part(projects, "widget", width=11.0)
    common_args = ["--projects-dir", str(projects), "--versions-dir", str(versions_dir)]

    assert cli.main(["save", "widget", "-m", "initial", *common_args]) == 0
    assert "Saved" in capsys.readouterr().out

    # Wait 1s only if needed? No, monotonic rev ensures distinct directory if needed,
    # and we test shorthand v1/v2 resolution.
    _make_part(projects, "widget", width=18.0)
    assert cli.main(["save", "widget", "-m", "wider", *common_args]) == 0
    capsys.readouterr()

    assert cli.main(["list", "widget", *common_args]) == 0
    out = capsys.readouterr().out
    assert "v1" in out and "v2" in out

    assert cli.main(["pin", "widget", "v1", *common_args]) == 0
    assert "Pinned" in capsys.readouterr().out

    assert cli.main(["diff", "widget", "v1", "v2", *common_args]) == 0
    diff_out = capsys.readouterr().out
    assert "WIDTH" in diff_out and "11" in diff_out and "18" in diff_out

    assert cli.main(["restore", "widget", "v1", "--dry-run", *common_args]) == 0
    assert "[dry-run]" in capsys.readouterr().out

    assert cli.main(["restore", "widget", "v1", *common_args]) == 0
    assert "Restored" in capsys.readouterr().out
    assert "WIDTH = 11.0" in (projects / "widget" / "part.py").read_text(encoding="utf-8")
