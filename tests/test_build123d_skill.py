"""Verify .claude/skills/ CAD skills and keep references/api.md synced with build123d."""

import importlib.util
from pathlib import Path

import pytest

bd = pytest.importorskip("build123d")

ROOT = Path(__file__).resolve().parents[1]
SKILLS_DIR = ROOT / ".claude" / "skills"
API_REFERENCE = SKILLS_DIR / "build123d" / "references" / "api.md"


def load_sync_module():
    """Load scripts/sync_build123d_skill.py without modifying sys.path."""
    spec = importlib.util.spec_from_file_location(
        "lc_sync_build123d_skill", ROOT / "scripts" / "sync_build123d_skill.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.mark.parametrize("skill_name", ["build123d", "fdm-part-design"])
def test_skill_files_have_frontmatter(skill_name):
    skill_file = SKILLS_DIR / skill_name / "SKILL.md"
    assert skill_file.is_file(), f"missing skill file: {skill_file}"
    text = skill_file.read_text(encoding="utf-8")
    assert text.startswith("---\n"), f"{skill_file} must start with YAML frontmatter"
    parts = text.split("---\n", 2)
    assert len(parts) == 3, f"{skill_file} has unclosed YAML frontmatter"
    frontmatter = parts[1]
    assert f"name: {skill_name}" in frontmatter
    assert "description:" in frontmatter


def test_api_reference_matches_installed_build123d():
    sync = load_sync_module()
    assert API_REFERENCE.is_file(), (
        f"missing {API_REFERENCE}; run .\\.venv\\Scripts\\python.exe "
        "scripts\\sync_build123d_skill.py"
    )
    actual = API_REFERENCE.read_text(encoding="utf-8")
    expected = sync.render_api_reference()
    assert f"build123d=={bd.__version__}" in actual
    assert actual == expected, (
        "build123d skill API reference is out of sync; run "
        ".\\.venv\\Scripts\\python.exe scripts\\sync_build123d_skill.py"
    )


def test_api_reference_contains_core_symbols():
    sync = load_sync_module()
    rendered = sync.render_api_reference()
    for heading in (
        "## 3D Primitives",
        "## 2D Sketch Primitives",
        "## 1D Lines, Arcs & Curves",
        "## Builders",
        "## Modeling & I/O Functions",
        "## Placement, Geometry & Assemblies",
        "## ShapeList Selectors",
        "## Enums",
    ):
        assert heading in rendered
    for symbol in (
        "Box(length:",
        "Cylinder(radius:",
        "extrude(",
        "ShapeList.filter_by",
        "Align",
        "GeomType",
    ):
        assert symbol in rendered


def test_sync_cli_writes_and_checks_in_tmp_path(tmp_path):
    sync = load_sync_module()
    out = tmp_path / "references" / "api.md"

    assert sync.main(["--check", "--output", str(out)]) == 1
    assert sync.main(["--output", str(out)]) == 0
    assert out.is_file()
    assert sync.main(["--check", "--output", str(out)]) == 0

    out.write_text(out.read_text(encoding="utf-8") + "\n<!-- stale -->\n", encoding="utf-8")
    assert sync.main(["--check", "--output", str(out)]) == 1
