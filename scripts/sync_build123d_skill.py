"""Generate and verify the local build123d API reference for .agents/skills/ and .claude/skills/.

Introspects the build123d package installed in the active Python environment (zero network
calls, zero extra dependencies) so references/api.md always matches requirements.txt.

Run from the repo root:
    .\\.venv\\Scripts\\python.exe scripts\\sync_build123d_skill.py
    .\\.venv\\Scripts\\python.exe scripts\\sync_build123d_skill.py --check
"""

from __future__ import annotations

import argparse
import enum
import inspect
import re
import sys
from pathlib import Path

import build123d as bd

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUTPUT = ROOT / ".agents" / "skills" / "build123d" / "references" / "api.md"
CLAUDE_OUTPUT = ROOT / ".claude" / "skills" / "build123d" / "references" / "api.md"

_SKIP_BASES = {
    "BaseCurveObject",
    "BaseEdgeObject",
    "BaseLineObject",
    "BasePartObject",
    "BaseSketchObject",
}

_PLACEMENT_AND_ASSEMBLY_NAMES = (
    "Axis",
    "Plane",
    "Vector",
    "Location",
    "Locations",
    "GridLocations",
    "HexLocations",
    "PolarLocations",
    "Pos",
    "Rot",
    "Rotation",
    "BoundBox",
    "OrientedBoundBox",
    "Compound",
    "Part",
    "Sketch",
    "Curve",
    "Solid",
    "Shell",
    "Face",
    "Wire",
    "Edge",
    "Vertex",
    "Mesher",
)

_LIST_METHODS = {
    "append",
    "clear",
    "copy",
    "count",
    "extend",
    "index",
    "insert",
    "pop",
    "remove",
    "reverse",
    "sort",
}

_MODULE_PREFIX_RE = re.compile(
    r"\b(?:build123d(?:\.[a-z_]+)+|collections\.abc|typing|os|datetime|_io"
    r"|OCP\.OCP\.[A-Za-z_]+)\."
)
_ENUM_REPR_RE = re.compile(r"<([A-Za-z_][A-Za-z0-9_]*\.[A-Za-z0-9_]+)(?:: [^>]+)?>")
_ADDR_RE = re.compile(r" at 0x[0-9a-fA-F]+")
# inspect renders typing constructs differently across Python versions (3.12 keeps
# `typing.BinaryIO` and `typing.Union[X, Y]`; newer versions drop the prefix and use
# `X | Y`). Normalise to the newer spelling so the reference is identical everywhere.
_TYPING_GENERIC_RE = re.compile(r"\b(Union|Optional)\[")


def installed_version() -> str:
    """Return the version string of the installed build123d package."""
    return str(bd.__version__)


def _split_top_level(args: str) -> list[str]:
    """Split a subscript argument list on commas that are not nested or quoted."""
    parts, depth, quote, start = [], 0, None, 0
    for i, ch in enumerate(args):
        if quote:
            if ch == quote:
                quote = None
        elif ch in "'\"":
            quote = ch
        elif ch in "[(":
            depth += 1
        elif ch in "])":
            depth -= 1
        elif ch == "," and depth == 0:
            parts.append(args[start:i].strip())
            start = i + 1
    parts.append(args[start:].strip())
    return parts


def _normalise_typing_generics(text: str) -> str:
    """Rewrite `Union[X, Y]` as `X | Y` and `Optional[X]` as `X | None`."""
    while True:
        match = _TYPING_GENERIC_RE.search(text)
        if not match:
            return text
        depth, quote, end = 0, None, None
        for i in range(match.end() - 1, len(text)):
            ch = text[i]
            if quote:
                if ch == quote:
                    quote = None
            elif ch in "'\"":
                quote = ch
            elif ch == "[":
                depth += 1
            elif ch == "]":
                depth -= 1
                if depth == 0:
                    end = i
                    break
        if end is None:  # unbalanced: leave the text as it is
            return text
        args = _split_top_level(text[match.end() : end])
        if match.group(1) == "Optional":
            args = [*args, "None"]
        text = text[: match.start()] + " | ".join(args) + text[end + 1 :]


def _clean_text(text: str) -> str:
    text = _ADDR_RE.sub("", text)
    text = _ENUM_REPR_RE.sub(r"\1", text)
    text = _MODULE_PREFIX_RE.sub("", text)
    text = _normalise_typing_generics(text)
    return " ".join(text.split())


def _format_sig(obj: object) -> str:
    try:
        sig = inspect.signature(obj)
        params = list(sig.parameters.values())
        if (
            inspect.isclass(obj)
            and len(params) == 2
            and params[0].kind == inspect.Parameter.VAR_POSITIONAL
            and params[1].kind == inspect.Parameter.VAR_KEYWORD
            and callable(getattr(obj, "__init__", None))
        ):
            init_sig = inspect.signature(obj.__init__)
            init_params = list(init_sig.parameters.values())
            if init_params and init_params[0].name == "self":
                init_params = init_params[1:]
            ret = (
                inspect.Signature.empty
                if init_sig.return_annotation in (None, "None")
                else init_sig.return_annotation
            )
            sig = init_sig.replace(parameters=init_params, return_annotation=ret)
        text = str(sig)
    except (TypeError, ValueError):
        return "(...)"
    return _clean_text(text)


def _first_doc_line(obj: object) -> str:
    doc = inspect.getdoc(obj)
    if not doc:
        return ""
    for line in doc.splitlines():
        stripped = line.strip()
        if stripped:
            if len(stripped) > 140:
                return stripped[:137].rstrip() + "..."
            return stripped
    return ""


def _format_entry(name: str, obj: object) -> str:
    sig = _format_sig(obj)
    summary = _first_doc_line(obj)
    if summary:
        return f"- `{name}{sig}` — {summary}"
    return f"- `{name}{sig}`"


def render_api_reference() -> str:
    """Render deterministic Markdown documenting the installed build123d public API."""
    version = installed_version()
    all_names = sorted(bd.__all__)

    parts_3d: list[str] = []
    sketches_2d: list[str] = []
    lines_1d: list[str] = []
    builders: list[str] = []
    functions: list[str] = []
    enums: list[str] = []
    joints: list[str] = []

    for name in all_names:
        if name in _SKIP_BASES:
            continue
        obj = getattr(bd, name)
        if inspect.isclass(obj):
            if issubclass(obj, enum.Enum):
                enums.append(name)
            elif name.startswith("Build"):
                builders.append(name)
            elif issubclass(obj, bd.BasePartObject):
                parts_3d.append(name)
            elif issubclass(obj, bd.BaseSketchObject):
                sketches_2d.append(name)
            elif issubclass(obj, (bd.BaseLineObject, bd.BaseEdgeObject, bd.BaseCurveObject)):
                lines_1d.append(name)
            elif issubclass(obj, bd.Joint):
                joints.append(name)
        elif inspect.isfunction(obj):
            functions.append(name)

    placement_and_assemblies = [
        name for name in _PLACEMENT_AND_ASSEMBLY_NAMES if hasattr(bd, name)
    ] + joints

    shapelist_methods = [
        name
        for name in sorted(dir(bd.ShapeList))
        if not name.startswith("_")
        and name not in _LIST_METHODS
        and callable(getattr(bd.ShapeList, name))
    ]

    lines: list[str] = [
        f"<!-- generated by scripts/sync_build123d_skill.py for build123d=={version} -->",
        "",
        f"# build123d {version} API Reference",
        "",
        "> Auto-generated from the installed `.venv` package by "
        "`scripts/sync_build123d_skill.py`. Do not edit by hand; re-run after upgrading "
        "`build123d` in `requirements.txt`.",
        "",
    ]

    sections: list[tuple[str, list[str]]] = [
        ("3D Primitives", [_format_entry(n, getattr(bd, n)) for n in parts_3d]),
        ("2D Sketch Primitives", [_format_entry(n, getattr(bd, n)) for n in sketches_2d]),
        ("1D Lines, Arcs & Curves", [_format_entry(n, getattr(bd, n)) for n in lines_1d]),
        ("Builders", [_format_entry(n, getattr(bd, n)) for n in builders]),
        ("Modeling & I/O Functions", [_format_entry(n, getattr(bd, n)) for n in functions]),
        (
            "Placement, Geometry & Assemblies",
            [_format_entry(n, getattr(bd, n)) for n in placement_and_assemblies],
        ),
        (
            "ShapeList Selectors",
            [_format_entry(f"ShapeList.{m}", getattr(bd.ShapeList, m)) for m in shapelist_methods],
        ),
        (
            "Enums",
            [
                f"- `{n}`: {', '.join(member.name for member in getattr(bd, n))}"
                for n in enums
            ],
        ),
    ]

    for title, entries in sections:
        lines.append(f"## {title}")
        lines.append("")
        lines.extend(entries)
        lines.append("")

    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=(
            "Generate or verify build123d references/api.md in .agents/skills/ and .claude/skills/."
        )
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=None,
        help=(
            "Single target Markdown path (default: sync both .agents/skills/ and .claude/skills/)."
        ),
    )
    parser.add_argument(
        "--check",
        action="store_true",
        help="Exit non-zero if any target file is missing or out of sync.",
    )
    args = parser.parse_args(argv)

    targets = [args.output] if args.output is not None else [DEFAULT_OUTPUT, CLAUDE_OUTPUT]
    version = installed_version()
    expected = render_api_reference()

    if args.check:
        rc = 0
        for target in targets:
            if not target.is_file():
                print(
                    f"MISSING: {target} does not exist. Run: "
                    r".\.venv\Scripts\python.exe scripts\sync_build123d_skill.py",
                    file=sys.stderr,
                )
                rc = 1
                continue
            actual = target.read_text(encoding="utf-8")
            if actual != expected:
                print(
                    f"OUT OF SYNC: {target} does not match build123d=={version}. Run: "
                    r".\.venv\Scripts\python.exe scripts\sync_build123d_skill.py",
                    file=sys.stderr,
                )
                rc = 1
                continue
            print(f"OK: {target} matches build123d=={version}")
        return rc

    for target in targets:
        target.parent.mkdir(parents=True, exist_ok=True)
        with target.open("w", encoding="utf-8", newline="\n") as handle:
            handle.write(expected)
        print(f"Wrote {target} for build123d=={version}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
