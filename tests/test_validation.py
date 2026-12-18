"""Review & validate flow: state, checklist, override, persistence, catalog API.

Everything runs against tmp_path; real projects/ and artifacts/versions/ are
never modified.
"""

import importlib.util
import json
import threading
from http.client import HTTPConnection
from pathlib import Path

import pytest

from light_cad import validation
from light_cad.parts import ROOT

README = """# Demo

## Critical measures

| Measure | Value (mm) | Tolerance (mm) | Why |
| --- | --- | --- | --- |
| Width | 20 | ± 0.1 | fits the slot |
"""

SPEC_MEASURES = """def modelled(part, shape):
    return {"Width": part.WIDTH}
"""


def _make_part(projects: Path, *, width: float = 20.0, readme: str = README) -> Path:
    folder = projects / "demo-part"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "part.py").write_text(
        f"WIDTH = {width}  # mm, part width [5..40; step 0.5]\n"
        "from build123d import Box\n"
        "def build():\n"
        "    return Box(WIDTH, 10, 5)\n",
        encoding="utf-8",
    )
    (folder / "README.md").write_text(readme, encoding="utf-8")
    (folder / "spec_measures.py").write_text(SPEC_MEASURES, encoding="utf-8")
    return folder


@pytest.fixture
def env(tmp_path: Path) -> tuple[Path, Path]:
    projects = tmp_path / "projects"
    versions_dir = tmp_path / "versions"
    projects.mkdir()
    versions_dir.mkdir()
    _make_part(projects)
    return projects, versions_dir


def _status(env, params=None):
    projects, versions_dir = env
    return validation.validation_status(
        "demo-part", params, projects_dir=projects, versions_dir=versions_dir
    )


def test_never_validated_then_validated(env):
    projects, versions_dir = env
    report = _status(env)
    assert report["state"] == "never-validated"
    assert report["validated"] is None
    assert report["diff"] is None
    assert report["can_validate"] is True
    assert {item["id"]: item["status"] for item in report["checklist"]} == {
        "builds": "pass",
        "critical-measures": "pass",
        "warnings": "pass",
    }
    json.dumps(report)  # JSON-serialisable

    accepted = validation.validate_piece(
        "demo-part", note="looks right", projects_dir=projects, versions_dir=versions_dir
    )
    assert accepted["state"] == "validated"
    assert accepted["validated"]["note"] == "looks right"
    assert accepted["validated"]["override"] is False
    assert accepted["snapshot"]["pinned"] is True
    assert accepted["snapshot"]["source"] == "validated"
    # Cheap state agrees, without building geometry.
    cheap = validation.validation_state(
        "demo-part", projects_dir=projects, versions_dir=versions_dir
    )
    assert cheap["state"] == "validated"


def test_param_change_is_changed_since_validated_with_diff(env):
    projects, versions_dir = env
    validation.validate_piece("demo-part", projects_dir=projects, versions_dir=versions_dir)
    report = _status(env, {"WIDTH": 25.0})
    assert report["state"] == "changed-since-validated"
    assert report["diff"]["params"] == [{"name": "WIDTH", "before": 20.0, "after": 25.0}]
    assert report["diff"]["code"]["files"] == []
    assert report["diff"]["measures"] == [
        {"label": "Width", "before": 20.0, "after": 25.0, "status": "off"}
    ]
    assert report["diff"]["inspect"]["volume_delta_mm3"] == 250.0


def test_source_change_is_changed_since_validated_with_code_diff(env):
    projects, versions_dir = env
    validation.validate_piece("demo-part", projects_dir=projects, versions_dir=versions_dir)
    _make_part(projects, width=21.0)
    report = _status(env)
    assert report["state"] == "changed-since-validated"
    assert report["diff"]["code"]["files"] == ["part.py"]
    assert "WIDTH = 21.0" in report["diff"]["code"]["diff"]


def test_blocking_failure_refuses_without_override(env):
    projects, versions_dir = env
    report = _status(env, {"WIDTH": 25.0})  # critical measure off by 5 mm
    assert report["requires_override"] is True
    assert report["can_validate"] is False
    with pytest.raises(validation.ValidationRefused) as refused:
        validation.validate_piece(
            "demo-part", {"WIDTH": 25.0}, projects_dir=projects, versions_dir=versions_dir
        )
    assert refused.value.report["state"] == "never-validated"
    # Nothing recorded.
    assert _status(env)["state"] == "never-validated"

    accepted = validation.validate_piece(
        "demo-part",
        {"WIDTH": 25.0},
        note="wider on purpose",
        override=True,
        projects_dir=projects,
        versions_dir=versions_dir,
    )
    assert accepted["state"] == "validated"
    assert accepted["validated"]["override"] is True
    assert accepted["validated"]["params"] == {"WIDTH": 25.0}


def test_validated_snapshot_survives_pruning(env):
    from light_cad import versions

    projects, versions_dir = env
    accepted = validation.validate_piece(
        "demo-part", projects_dir=projects, versions_dir=versions_dir
    )
    validated_id = accepted["snapshot"]["id"]
    for width in (21.0, 22.0, 23.0):
        _make_part(projects, width=width)
        versions.record_snapshot(
            "demo-part", source="manual", projects_dir=projects, versions_dir=versions_dir
        )
    removed = versions.prune_versions("demo-part", keep=0, versions_dir=versions_dir)
    assert validated_id not in removed
    assert versions.get_version("demo-part", validated_id, versions_dir=versions_dir)["pinned"]


def test_no_critical_measures_is_unavailable_not_blocking(env):
    projects, versions_dir = env
    _make_part(projects, readme="# Demo\n")
    report = _status(env)
    measures = next(i for i in report["checklist"] if i["id"] == "critical-measures")
    assert measures["status"] == "unavailable"
    assert report["can_validate"] is True


def test_invalid_inputs(env):
    projects, versions_dir = env
    with pytest.raises(ValueError):
        validation.validate_piece(
            "demo-part", note=3, projects_dir=projects, versions_dir=versions_dir
        )
    with pytest.raises(ValueError):
        validation.validate_piece(
            "demo-part", override="yes", projects_dir=projects, versions_dir=versions_dir
        )
    with pytest.raises(ValueError):
        _status(env, {"NOPE": 1})
    with pytest.raises(ValueError):
        validation.validation_status(
            "../demo-part", projects_dir=projects, versions_dir=versions_dir
        )


def _load_serve():
    path = ROOT / "scripts" / "serve_catalog.py"
    spec = importlib.util.spec_from_file_location("lc_serve_catalog_validation", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_catalog_validation_api(tmp_path):
    serve = _load_serve()
    calls = []

    def fake_validation(action, piece, params, note, override):
        calls.append((action, piece, params, note, override))
        return {"state": "validated", "action": action}

    site = tmp_path / "site"
    site.mkdir()
    (site / "index.html").write_text("<html></html>", encoding="utf-8")
    server = serve.make_server(
        "127.0.0.1", 0, site, validation=fake_validation
    )
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        def post(path, body):
            conn = HTTPConnection("127.0.0.1", port, timeout=5)
            conn.request(
                "POST",
                path,
                body=json.dumps(body),
                headers={
                    "Content-Type": "application/json",
                    "Origin": f"http://127.0.0.1:{port}",
                },
            )
            response = conn.getresponse()
            data = json.loads(response.read())
            conn.close()
            return response.status, data

        status, data = post(
            "/api/validation", {"piece": "calibration-holes", "params": {}}
        )
        assert status == 200 and data["action"] == "status"
        status, data = post(
            "/api/validation/validate",
            {
                "piece": "calibration-holes",
                "params": {},
                "note": "ok",
                "override": True,
            },
        )
        assert status == 200 and data["action"] == "validate"
        assert calls[-1] == ("validate", "calibration-holes", {}, "ok", True)
        # Strict bodies and unknown pieces are refused before the worker runs.
        assert post("/api/validation", {"piece": "calibration-holes"})[0] == 400
        assert post(
            "/api/validation/validate",
            {"piece": "calibration-holes", "params": {}, "override": "yes"},
        )[0] == 400
        assert post("/api/validation", {"piece": "nope", "params": {}})[0] == 404
    finally:
        server.shutdown()
        server.server_close()
