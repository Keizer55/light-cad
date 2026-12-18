"""Verify .agents/skills/, .claude/skills/ mirrors, .claude/commands/ wrappers, and api.md."""

import importlib.util
from pathlib import Path

import pytest

bd = pytest.importorskip("build123d")

ROOT = Path(__file__).resolve().parents[1]
AGENTS_SKILLS_DIR = ROOT / ".agents" / "skills"
CLAUDE_SKILLS_DIR = ROOT / ".claude" / "skills"
CLAUDE_COMMANDS_DIR = ROOT / ".claude" / "commands"
AGENTS_API_REFERENCE = AGENTS_SKILLS_DIR / "build123d" / "references" / "api.md"
CLAUDE_API_REFERENCE = CLAUDE_SKILLS_DIR / "build123d" / "references" / "api.md"

ALL_SKILLS = (
    "build123d",
    "fdm-part-design",
    "new-piece",
    "print-setup",
    "print-issue",
    "threads-gears",
)
CAD_SKILLS = ("build123d", "fdm-part-design")
WORKFLOW_COMMANDS = ("new-piece", "print-setup", "print-issue", "threads-gears")


def load_sync_module():
    """Load scripts/sync_build123d_skill.py without modifying sys.path."""
    spec = importlib.util.spec_from_file_location(
        "lc_sync_build123d_skill", ROOT / "scripts" / "sync_build123d_skill.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _assert_frontmatter(md_path: Path, expected_keys: dict[str, str] | None = None):
    assert md_path.is_file(), f"missing file: {md_path}"
    text = md_path.read_text(encoding="utf-8")
    assert text.startswith("---\n"), f"{md_path} must start with YAML frontmatter"
    parts = text.split("---\n", 2)
    assert len(parts) == 3, f"{md_path} has unclosed YAML frontmatter"
    frontmatter = parts[1]
    assert "description:" in frontmatter
    for key, value in (expected_keys or {}).items():
        assert f"{key}: {value}" in frontmatter
    return text


@pytest.mark.parametrize("skill_name", ALL_SKILLS)
def test_canonical_skills_have_frontmatter(skill_name):
    _assert_frontmatter(AGENTS_SKILLS_DIR / skill_name / "SKILL.md", {"name": skill_name})


@pytest.mark.parametrize("skill_name", CAD_SKILLS)
def test_claude_cad_skills_mirror_canonical(skill_name):
    canonical = (AGENTS_SKILLS_DIR / skill_name / "SKILL.md").read_text(encoding="utf-8")
    claude_copy = (CLAUDE_SKILLS_DIR / skill_name / "SKILL.md").read_text(encoding="utf-8")
    assert claude_copy == canonical


@pytest.mark.parametrize("command_name", WORKFLOW_COMMANDS)
def test_claude_commands_wrap_canonical_skills(command_name):
    cmd_path = CLAUDE_COMMANDS_DIR / f"{command_name}.md"
    text = _assert_frontmatter(cmd_path)
    assert f".agents/skills/{command_name}/SKILL.md" in text


@pytest.mark.parametrize("api_reference", [AGENTS_API_REFERENCE, CLAUDE_API_REFERENCE])
def test_api_reference_matches_installed_build123d(api_reference):
    sync = load_sync_module()
    assert api_reference.is_file(), (
        f"missing {api_reference}; run .\\.venv\\Scripts\\python.exe "
        "scripts\\sync_build123d_skill.py"
    )
    actual = api_reference.read_text(encoding="utf-8")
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


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        # Python 3.12 spelling vs the newer one the committed reference uses.
        ("file_path: typing.BinaryIO", "file_path: BinaryIO"),
        ("dxf_file: typing.TextIO | typing.BinaryIO", "dxf_file: TextIO | BinaryIO"),
        (
            "label_by: typing.Union[typing.Literal['id', 'class'], str] = 'id'",
            "label_by: Literal['id', 'class'] | str = 'id'",
        ),
        ("x: typing.Optional[int]", "x: int | None"),
        ("x: dict[str, typing.Union[int, str]]", "x: dict[str, int | str]"),
    ],
)
def test_clean_text_normalises_typing_spellings(raw, expected):
    sync = load_sync_module()
    assert sync._clean_text(raw) == expected
