"""Tests for Enfoque 2 Projects, template variants, locking, versions, catalog, and API.

Everything runs against `tmp_path`; tracked `projects/` and `artifacts/` are never modified.
"""

from __future__ import annotations

import importlib.util
import json
import threading
from http.client import HTTPConnection
from pathlib import Path

import pytest

pytest.importorskip("build123d")

from light_cad import (  # noqa: E402
    RequestError,
    build_fingerprint,
    build_identity,
    create_project,
    create_variant,
    delete_project,
    delete_variant,
    duplicate_variant,
    get_project,
    list_projects,
    load_module,
    piece_ids,
    read_piece_meta,
    read_variant,
    spec,
    update_project,
    update_variant,
    validate_request,
    versions,
)
from light_cad.parts import ROOT  # noqa: E402
from light_cad.projects import ProjectError  # noqa: E402

TEMPLATE_SCRIPT = '''"""Simple parametric block template."""

from build123d import Box

WIDTH = 20.0  # mm, block width [5..80]
HEIGHT = 10.0  # mm, block height [2..50]
HALF_WIDTH = WIDTH / 2


def build():
    return Box(WIDTH, HEIGHT, 5.0)
'''

CUSTOM_PART_SCRIPT = '''"""Custom code-backed part inside a project."""

from build123d import Cylinder

RADIUS = 8.0  # mm, peg radius [2..30]


def build():
    return Cylinder(RADIUS, 12.0)
'''

TEMPLATE_README = """# Demo block

> Simple template block for testing variants.

| Field | Value |
| --- | --- |
| **Status** | 🚧 Modeling |

## Critical dimensions

| Measure | Spec | Tolerance | Note |
| --- | --- | --- | --- |
| Width | 20 mm | ±0.5 mm | X axis |
"""

TEMPLATE_MEASURES = """from light_cad.measure import size

def modelled(part, shape):
    return {"Width": size(shape)[0]}
"""


def _load_script(name: str):
    path = ROOT / "scripts" / f"{name}.py"
    module_spec = importlib.util.spec_from_file_location(f"lc_{name}", path)
    module = importlib.util.module_from_spec(module_spec)
    module_spec.loader.exec_module(module)
    return module


@pytest.fixture
def env(tmp_path: Path):
    projects_dir = tmp_path / "projects"
    versions_dir = tmp_path / "versions"
    projects_dir.mkdir()
    versions_dir.mkdir()

    tpl = projects_dir / "demo-block"
    tpl.mkdir()
    (tpl / "block.py").write_text(TEMPLATE_SCRIPT, encoding="utf-8")
    (tpl / "README.md").write_text(TEMPLATE_README, encoding="utf-8")
    (tpl / "spec_measures.py").write_text(TEMPLATE_MEASURES, encoding="utf-8")
    return tmp_path, projects_dir, versions_dir


def test_project_crud_and_guards(env):
    _, projects_dir, _ = env

    proj = create_project(
        "Camera shelf",
        description="Horizontal lens supports",
        projects_dir=projects_dir,
    )
    assert proj["id"] == "camera-shelf"
    assert proj["part_count"] == 0
    assert proj["fixed_count"] == 0

    listed = list_projects(projects_dir=projects_dir)
    assert [p["id"] for p in listed] == ["camera-shelf"]
    assert get_project("camera-shelf", projects_dir=projects_dir)["name"] == "Camera shelf"

    updated = update_project(
        "camera-shelf",
        name="Lens shelf",
        description="Updated description",
        projects_dir=projects_dir,
    )
    assert updated["name"] == "Lens shelf"
    assert updated["description"] == "Updated description"

    # Duplicate slug refused with 409
    with pytest.raises(ProjectError) as dup:
        create_project("Lens shelf", slug="camera-shelf", projects_dir=projects_dir)
    assert dup.value.status == 409

    # Traversal / unsafe slugs rejected
    for bad in ("../escape", "_private", ".hidden", "a/b", "a\\b", ""):
        with pytest.raises(ProjectError):
            create_project("Bad", slug=bad, projects_dir=projects_dir)

    # Non-empty project refuses deletion with 409
    create_variant(
        "camera-shelf",
        "Sony 50",
        "demo-block",
        {"WIDTH": 34.0},
        locked=True,
        projects_dir=projects_dir,
    )
    with pytest.raises(ProjectError) as busy:
        delete_project("camera-shelf", projects_dir=projects_dir)
    assert busy.value.status == 409

    # Empty after variant deletion -> succeeds
    delete_variant("camera-shelf/sony-50", projects_dir=projects_dir)
    delete_project("camera-shelf", projects_dir=projects_dir)
    assert list_projects(projects_dir=projects_dir) == []


def test_discovery_overrides_and_reset_to_template_default(env):
    _, projects_dir, _ = env
    create_project("Camera shelf", projects_dir=projects_dir)
    variant = create_variant(
        "camera-shelf",
        "Wide block",
        "demo-block",
        {"WIDTH": 40.0},
        locked=False,
        projects_dir=projects_dir,
    )
    vid = variant["id"]
    assert vid == "camera-shelf/wide-block"

    # Also drop a custom script-backed part inside the same project.
    custom = projects_dir / "camera-shelf" / "spacer-peg"
    custom.mkdir()
    (custom / "peg.py").write_text(CUSTOM_PART_SCRIPT, encoding="utf-8")

    ids = piece_ids(projects_dir=projects_dir)
    assert ids == ["camera-shelf/spacer-peg", "camera-shelf/wide-block", "demo-block"]

    # Variant loads saved params & recomputes derived constants.
    mod = load_module(vid, projects_dir=projects_dir)
    assert mod.WIDTH == pytest.approx(40.0)
    assert mod.HALF_WIDTH == pytest.approx(20.0)
    assert mod.build().bounding_box().size.X == pytest.approx(40.0)

    # Extra override layers on top.
    mod2 = load_module(vid, overrides={"WIDTH": 32.0}, projects_dir=projects_dir)
    assert mod2.WIDTH == pytest.approx(32.0)

    # Resetting back to template default (20.0) is kept in clean overrides (not dropped!).
    _, clean = validate_request(vid, {"WIDTH": 20.0}, projects_dir=projects_dir)
    assert clean == {"WIDTH": 20.0}
    mod_reset = load_module(vid, overrides=clean, projects_dir=projects_dir)
    assert mod_reset.WIDTH == pytest.approx(20.0)


def test_lock_enforcement_unlock_duplicate_and_locked_template(env):
    _, projects_dir, _ = env
    create_project("Camera shelf", projects_dir=projects_dir)

    # Even if a standalone template is marked locked via meta.json, creating a variant still works.
    update_variant("demo-block", locked=True, notes="Template locked", projects_dir=projects_dir)
    assert read_piece_meta("demo-block", projects_dir=projects_dir)["locked"] is True

    fixed = create_variant(
        "camera-shelf",
        "Sony FE 50",
        "demo-block",
        {"WIDTH": 35.0, "HEIGHT": 15.0},
        locked=True,
        notes="Measured with calipers",
        projects_dir=projects_dir,
    )
    fid = fixed["id"]
    assert read_variant(fid, projects_dir=projects_dir)["locked"] is True

    # Empty params or matching saved values succeed on locked part.
    assert validate_request(fid, {}, projects_dir=projects_dir) == (fid, {})
    assert validate_request(fid, {"WIDTH": 35.0}, projects_dir=projects_dir) == (fid, {})

    # Differing parameter raises 409 unless allow_locked=True.
    with pytest.raises(RequestError) as refused:
        validate_request(fid, {"WIDTH": 42.0}, projects_dir=projects_dir)
    assert refused.value.status == 409
    assert validate_request(fid, {"WIDTH": 42.0}, projects_dir=projects_dir, allow_locked=True) == (
        fid,
        {"WIDTH": 42.0},
    )

    # update_variant refuses changing params while locked.
    with pytest.raises(ProjectError) as upd_refused:
        update_variant(fid, parameters={"WIDTH": 42.0}, projects_dir=projects_dir)
    assert upd_refused.value.status == 409

    # Duplicating a locked variant yields an editable copy with the same parameters.
    copy = duplicate_variant(fid, projects_dir=projects_dir)
    assert copy["locked"] is False
    assert copy["parameters"] == {"WIDTH": 35.0, "HEIGHT": 15.0}
    assert copy["name"].endswith("(copy)")
    assert validate_request(copy["id"], {"WIDTH": 42.0}, projects_dir=projects_dir) == (
        copy["id"],
        {"WIDTH": 42.0},
    )

    # Unlocking in place enables parameter edits.
    unlocked = update_variant(
        fid, locked=False, parameters={"WIDTH": 42.0, "HEIGHT": 15.0}, projects_dir=projects_dir
    )
    assert unlocked["locked"] is False
    assert unlocked["parameters"]["WIDTH"] == 42.0


def test_identity_versions_and_spec_fallback(env):
    root, projects_dir, versions_dir = env
    create_project("Camera shelf", projects_dir=projects_dir)
    v_a = create_variant(
        "camera-shelf",
        "Block A",
        "demo-block",
        {"WIDTH": 30.0},
        locked=False,
        notes="Initial",
        projects_dir=projects_dir,
    )
    v_b = create_variant(
        "camera-shelf",
        "Block B",
        "demo-block",
        {"WIDTH": 50.0},
        locked=False,
        projects_dir=projects_dir,
    )

    id_a = build_identity(v_a["id"], projects_dir=projects_dir)
    id_b = build_identity(v_b["id"], projects_dir=projects_dir)
    assert id_a["params"]["WIDTH"] == 30.0
    assert id_b["params"]["WIDTH"] == 50.0
    assert id_a["fingerprint"] != id_b["fingerprint"]
    assert "variant.json" in id_a["files"]

    # Toggling locked or editing notes does NOT alter model_hash or build fingerprint.
    snap1 = versions.record_snapshot(
        v_a["id"], source="manual", projects_dir=projects_dir, versions_dir=versions_dir
    )
    assert snap1["created"] is True
    assert snap1["params"]["WIDTH"] == 30.0
    assert (versions_dir / "camera-shelf__block-a").is_dir()

    update_variant(
        v_a["id"], locked=True, notes="Calibrated note", projects_dir=projects_dir
    )
    assert build_fingerprint(v_a["id"], projects_dir=projects_dir) == id_a["fingerprint"]
    snap_same = versions.record_snapshot(
        v_a["id"], source="catalog", projects_dir=projects_dir, versions_dir=versions_dir
    )
    assert snap_same["created"] is False

    # Changing parameters creates v2 and diffs accurately.
    update_variant(
        v_a["id"], locked=False, parameters={"WIDTH": 36.0}, projects_dir=projects_dir
    )
    diff = versions.diff_versions(
        v_a["id"], snap1["id"], None, projects_dir=projects_dir, versions_dir=versions_dir
    )
    assert diff["params"] == [{"name": "WIDTH", "before": 30.0, "after": 36.0, "unit": "mm"}]

    # Restore reverts variant.json only — never dumps template *.py inside variant folder.
    versions.restore_version(
        v_a["id"], snap1["id"], backup=True, projects_dir=projects_dir, versions_dir=versions_dir
    )
    assert read_variant(v_a["id"], projects_dir=projects_dir)["parameters"]["WIDTH"] == 30.0
    assert not list((projects_dir / v_a["id"]).glob("*.py"))

    # spec.dimensions falls back to template README.md and spec_measures.py.
    mod = load_module(v_a["id"], projects_dir=projects_dir)
    dims = spec.dimensions(v_a["id"], mod, mod.build(), root=root)
    assert dims["error"] == ""
    assert dims["rows"][0]["modelled"] == pytest.approx(30.0)


@pytest.mark.slow
def test_build_catalog_includes_projects_and_variant_metadata(env):
    tmp_path, projects_dir, versions_dir = env
    create_project("Camera shelf", description="E-mount stands", projects_dir=projects_dir)
    create_variant(
        "camera-shelf",
        "Sony FE 50",
        "demo-block",
        {"WIDTH": 35.0},
        locked=True,
        notes="Calibrated",
        projects_dir=projects_dir,
    )
    builder = _load_script("build_catalog")
    site = tmp_path / "site"
    manifest = builder.build_catalog(
        site, workers=1, versions_dir=versions_dir, snapshot=True, projects_dir=projects_dir
    )
    assert len(manifest["projects"]) == 1
    assert manifest["projects"][0]["id"] == "camera-shelf"
    assert manifest["projects"][0]["fixed_count"] == 1

    by_id = {p["id"]: p for p in manifest["pieces"]}
    variant = by_id["camera-shelf/sony-fe-50"]
    assert variant["title"] == "Sony FE 50"
    assert variant["project"] == "camera-shelf"
    assert variant["template"] == "demo-block"
    assert variant["locked"] is True
    assert variant["notes"] == "Calibrated"
    assert variant["is_variant"] is True
    assert variant["saved_params"] == {"WIDTH": 35.0}
    assert any(d["name"].startswith("sony-fe-50") for d in variant["downloads"])


def test_serve_catalog_projects_and_variants_http(env):
    tmp_path, projects_dir, _ = env
    serve = _load_script("serve_catalog")
    site = tmp_path / "site"
    site.mkdir()
    (site / "manifest.json").write_text(
        json.dumps({"generated": "2026-12-21", "projects": [], "pieces": [], "illustrations": [], "docs": []}),
        encoding="utf-8",
    )

    server = serve.make_server(
        "127.0.0.1",
        0,
        site,
        list_projects_fn=lambda: serve.run_list_projects(projects_dir),
        create_project_fn=lambda req, s: serve.run_create_project(req, s, projects_dir),
        update_project_fn=lambda req, s: serve.run_update_project(req, s, projects_dir),
        delete_project_fn=lambda req, s: serve.run_delete_project(req, s, projects_dir),
        create_variant_fn=lambda req, s: serve.run_create_variant(
            req, s, projects_dir, rebuild_site=False
        ),
        update_variant_fn=lambda req, s: serve.run_update_variant(
            req, s, projects_dir, rebuild_site=False
        ),
        duplicate_variant_fn=lambda req, s: serve.run_duplicate_variant(
            req, s, projects_dir, rebuild_site=False
        ),
        delete_variant_fn=lambda req, s: serve.run_delete_variant(req, s, projects_dir),
    )
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()

    def request(method, path, body=None, headers=None):
        payload = json.dumps(body).encode("utf-8") if body is not None else None
        sent = {"Host": f"127.0.0.1:{port}"}
        if payload is not None:
            sent["Origin"] = f"http://127.0.0.1:{port}"
            sent["Content-Type"] = "application/json"
            sent["Content-Length"] = str(len(payload))
        sent.update(headers or {})
        conn = HTTPConnection("127.0.0.1", port, timeout=10)
        try:
            conn.request(method, path, body=payload, headers=sent)
            resp = conn.getresponse()
            return resp.status, json.loads(resp.read().decode("utf-8"))
        finally:
            conn.close()

    try:
        # Foreign origin refused
        st, _ = request("POST", "/api/projects", {"name": "Nope"}, {"Origin": "https://evil.example"})
        assert st == 403

        # Create, list, update project
        st, data = request("POST", "/api/projects", {"name": "Camera shelf", "description": "Lenses"})
        assert st == 200 and data["project"]["id"] == "camera-shelf"
        st, data = request("GET", "/api/projects")
        assert st == 200 and len(data["projects"]) == 1
        st, data = request("POST", "/api/projects/update", {"id": "camera-shelf", "name": "Optics"})
        assert st == 200 and data["project"]["name"] == "Optics"

        # Create locked variant, block param edit with 409, duplicate as editable, delete
        st, data = request(
            "POST",
            "/api/variants/create",
            {
                "project": "camera-shelf",
                "template": "demo-block",
                "name": "Sony 50",
                "parameters": {"WIDTH": 35.0},
                "locked": True,
            },
        )
        assert st == 200
        vid = data["variant"]["id"]

        st, _ = request(
            "POST", "/api/variants/update", {"piece": vid, "parameters": {"WIDTH": 45.0}}
        )
        assert st == 409

        st, data = request("POST", "/api/variants/duplicate", {"piece": vid})
        assert st == 200 and data["variant"]["locked"] is False
        copy_id = data["variant"]["id"]

        # Unlocking works, non-empty project delete returns 409, deleting both allows delete
        st, data = request("POST", "/api/variants/update", {"piece": vid, "locked": False})
        assert st == 200 and data["variant"]["locked"] is False
        st, _ = request("POST", "/api/projects/delete", {"id": "camera-shelf"})
        assert st == 409

        st, _ = request("POST", "/api/variants/delete", {"piece": copy_id})
        assert st == 200
        st, _ = request("POST", "/api/variants/delete", {"piece": vid})
        assert st == 200
        st, _ = request("POST", "/api/projects/delete", {"id": "camera-shelf"})
        assert st == 200
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=10)
