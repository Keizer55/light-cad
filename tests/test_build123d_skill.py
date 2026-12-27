"""Verify .agents/skills/, .claude/skills/ mirrors, .claude/commands/ wrappers, and api.md."""

import importlib.util
import re
import subprocess
import sys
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
    "light-cad",
)
CAD_SKILLS = ("build123d", "fdm-part-design")
WORKFLOW_COMMANDS = ("new-piece", "print-setup", "print-issue", "threads-gears")
LIGHT_CAD_DIR = AGENTS_SKILLS_DIR / "light-cad"
# Copied from TOOLS in light-cad-server's server/app/mcp_server.py (not present in CI).
MCP_TOOLS = {
    "list_projects",
    "create_project",
    "update_project",
    "delete_project",
    "create_part",
    "update_part",
    "duplicate_part",
    "delete_draft",
    "delete_part",
    "create_draft",
    "set_parameter",
    "export_part",
    "list_library",
    "list_drafts",
    "get_draft",
    "edit_draft",
    "list_draft_references",
    "get_draft_reference",
    "add_draft_reference",
    "edit_draft_reference",
    "remove_draft_reference",
    "create_upload_link",
    "create_step_part_link",
    "create_part_revision_link",
    "get_project",
    "get_storage",
    "delete_revision_models",
    "set_part_measures",
    "list_part_revisions",
    "restore_part_revision",
    "get_assembly",
    "assign_assembly_parts",
    "create_part_from_assembly",
    "create_group",
    "update_group",
    "delete_group",
    "set_group_part",
    "get_design_brief",
    "log_print",
    "list_prints",
    "delete_print",
    "prepare_strength_study",
    "set_print_result",
    "create_bed_link",
    "list_beds",
    "update_bed",
    "delete_bed",
    "create_parts_from_assembly",
    "revise_parts_from_assembly",
    "view_part",
    "get_print_facts",
    "get_project_measures",
    "mark_measures_reviewed",
    "create_download_link",
    "set_part_source",
    "create_source_link",
    "get_part_source",
    "check_clashes",
    "list_stock",
    "save_stock_items",
    "delete_stock_item",
}
# A backticked name starting like this is read as an MCP tool name.
_VERBS = "list|create|update|delete|duplicate|set|export|get|edit|add|remove|log|save"
TOOL_NAME = re.compile(rf"`((?:{_VERBS})_\w+)")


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


def _files(folder: Path) -> dict[str, str]:
    return {
        path.relative_to(folder).as_posix(): path.read_text(encoding="utf-8")
        for path in folder.rglob("*")
        if path.is_file()
    }


def test_claude_light_cad_skill_mirrors_canonical():
    assert _files(CLAUDE_SKILLS_DIR / "light-cad") == _files(LIGHT_CAD_DIR)


def test_light_cad_skill_is_agent_agnostic_and_small():
    text = (LIGHT_CAD_DIR / "SKILL.md").read_text(encoding="utf-8")
    frontmatter = text.split("---\n", 2)[1]
    fields = dict(line.split(": ", 1) for line in frontmatter.splitlines())
    assert set(fields) == {"name", "description", "license"}
    assert fields["license"] == "MIT"
    assert 0 < len(fields["description"]) <= 1024
    assert len(text.splitlines()) <= 150

    slash_command = re.compile(rf"(?<![\w./-])/(?:{'|'.join(WORKFLOW_COMMANDS)})\b")
    for name, content in _files(LIGHT_CAD_DIR).items():
        assert not slash_command.search(content), name
        if name != "references/core-repo.md":
            assert "\\" not in content, name


def test_light_cad_skill_links_and_tool_names():
    files = _files(LIGHT_CAD_DIR)
    linked = set(re.findall(r"references/[\w-]+\.md", files["SKILL.md"]))
    assert linked == {name for name in files if name.startswith("references/")}
    for name, content in files.items():
        for target in re.findall(r"\]\(([\w./-]+\.md)\)", content):
            assert ((LIGHT_CAD_DIR / name).parent / target).is_file(), (name, target)
        assert set(TOOL_NAME.findall(content)) <= MCP_TOOLS, name


def test_light_cad_python_example_exports_named_solids(tmp_path):
    text = (LIGHT_CAD_DIR / "references" / "python-step.md").read_text(encoding="utf-8")
    [code] = re.findall(r"```python\n(.*?)```", text, re.S)
    assert f'"build123d=={bd.__version__}"' in text
    (tmp_path / "example.py").write_text(code, encoding="utf-8")
    subprocess.run([sys.executable, "example.py"], cwd=tmp_path, check=True, timeout=120)

    parts = bd.import_step(tmp_path / "pin-holder.step").children
    assert [part.label for part in parts] == ["base", "pin", "pin"]
    assert all(part.is_valid and len(part.solids()) == 1 for part in parts)
    base, *pins = parts
    assert tuple(base.bounding_box().size) == pytest.approx((44, 20, 8), abs=1e-3)
    for pin in pins:
        assert base.distance_to(pin) == pytest.approx(0, abs=1e-6)  # rests on the hole floor
        assert (base & pin) is None or (base & pin).volume == pytest.approx(0, abs=1e-6)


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
