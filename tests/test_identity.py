"""Build identity: deterministic fingerprint of piece + params + core version.

Everything goes to tmp_path; the real part scripts are only read. The script
below raises if it is ever run, which is how the tests prove the identity is
computed without executing the part or building geometry.
"""

import json

import pytest

pytest.importorskip("build123d")

import light_cad  # noqa: E402
from light_cad import build_fingerprint, build_identity  # noqa: E402
from light_cad.parts import RequestError  # noqa: E402

SOURCE = (
    "WIDTH = 15.5  # mm, total width\n"
    "HEIGHT = 6  # mm, declared a plain number below\n"
    "COUNT = 5  # slots per face [1..12]\n"
    "ROUNDED = True  # rounded corners\n"
    "MATERIAL = 'PLA'  # filament\n"
    "PARAMS = {\n"
    "    'HEIGHT': {'type': 'number'},\n"
    "    'ROUNDED': {'type': 'boolean'},\n"
    "    'MATERIAL': {'type': 'string', 'choices': ['PLA', 'PETG']},\n"
    "}\n"
    "\n"
    "raise RuntimeError('identity must not run the part script')\n"
    "\n"
    "def build():\n"
    "    return WIDTH\n"
)


@pytest.fixture
def projects(tmp_path):
    folder = tmp_path / "widget"
    folder.mkdir()
    (folder / "part.py").write_text(SOURCE, encoding="utf-8")
    return tmp_path


def identity(projects, params=None):
    return build_identity("widget", params, projects_dir=projects)


def test_identity_shape_and_json(projects):
    result = identity(projects, {"WIDTH": 20})
    assert result["schema"] == "light-cad/build-identity@1"
    assert result["piece"] == "widget"
    assert result["core_version"] == light_cad.__version__
    assert result["script"] == "part.py"
    assert result["files"] == ["part.py"]
    assert len(result["source_hash"]) == 64
    assert len(result["fingerprint"]) == 64
    assert result["params"] == {
        "WIDTH": 20.0,
        "HEIGHT": 6.0,
        "COUNT": 5,
        "ROUNDED": True,
        "MATERIAL": "PLA",
    }
    assert json.loads(json.dumps(result)) == result
    assert build_fingerprint("widget", {"WIDTH": 20}, projects_dir=projects) == (
        result["fingerprint"]
    )


def test_deterministic_and_ordering_and_spelling(projects):
    base = identity(projects, {"WIDTH": 20, "COUNT": 7})["fingerprint"]
    assert identity(projects, {"COUNT": 7, "WIDTH": 20.0})["fingerprint"] == base
    # HEIGHT is a number parameter: 6, 6.0 and the explicit default are one build.
    assert identity(projects, {"HEIGHT": 6})["fingerprint"] == identity(projects)["fingerprint"]
    assert identity(projects, {"HEIGHT": 6.0})["fingerprint"] == identity(projects)[
        "fingerprint"
    ]


def test_defaults_vs_explicit_defaults(projects):
    explicit = {"WIDTH": 15.5, "COUNT": 5, "ROUNDED": True, "MATERIAL": "PLA"}
    assert identity(projects, explicit)["fingerprint"] == identity(projects)["fingerprint"]


def test_param_change_changes_fingerprint(projects):
    base = identity(projects)["fingerprint"]
    for params in (
        {"WIDTH": 16},
        {"COUNT": 6},
        {"ROUNDED": False},
        {"MATERIAL": "PETG"},
    ):
        assert identity(projects, params)["fingerprint"] != base


def test_source_change_changes_fingerprint(projects):
    base = identity(projects)
    script = projects / "widget" / "part.py"
    script.write_text(SOURCE + "# a comment\n", encoding="utf-8")
    changed = identity(projects)
    assert changed["source_hash"] != base["source_hash"]
    assert changed["fingerprint"] != base["fingerprint"]
    assert changed["params"] == base["params"]


def test_helper_file_change_changes_fingerprint(projects):
    base = identity(projects)["fingerprint"]
    (projects / "widget" / "helper.py").write_text("EXTRA = 1\n", encoding="utf-8")
    assert identity(projects)["fingerprint"] != base


def test_core_version_change_changes_fingerprint(projects, monkeypatch):
    base = identity(projects)["fingerprint"]
    monkeypatch.setattr(light_cad, "__version__", "9.9.9")
    changed = identity(projects)
    assert changed["core_version"] == "9.9.9"
    assert changed["fingerprint"] != base


def test_boolean_is_not_one(projects):
    with pytest.raises(RequestError):
        identity(projects, {"ROUNDED": 1})
    # And a boolean parameter never canonicalises to a number.
    assert identity(projects)["params"]["ROUNDED"] is True


def test_invalid_params_raise_request_error(projects):
    with pytest.raises(RequestError):
        identity(projects, {"NOPE": 1})
    with pytest.raises(RequestError):
        identity(projects, {"COUNT": 99})
    with pytest.raises(RequestError):
        build_identity("no-such-piece", projects_dir=projects)


def test_real_piece_identity_is_stable():
    first = build_identity("calibration-clearance", {"FIRST_CLEARANCE": 0.15})
    second = build_identity("calibration-clearance", {"FIRST_CLEARANCE": 0.15})
    assert first == second
    assert first["params"]["FIRST_CLEARANCE"] == 0.15
    assert "clearance.py" in first["files"]
    assert first["fingerprint"] != build_fingerprint("calibration-clearance")
