"""Reads a piece's README (critical measures, print log) and sets the modelled measures beside it.

Used by `scripts/build_catalog.py` (static pages) and `scripts/regenerate.py` (a model rebuilt
with other parameters), so both show the same table.

The specified values are the ones written in the README's critical-measures table. The modelled
values come from an optional `projects/<piece>/spec_measures.py` that defines
`modelled(part, shape) -> {row label: number or function}`, measured with `light_cad/measure.py`.
A row with no such value is shown as specified only: nothing is estimated.

A measure that is a distance between two points of the model may give a `measure.Segment`
(from `thickness_segment`, `gap_segment`, ...) instead of a number: its length is the value and
its end points, in CAD coordinates, are the row's `ends`, which the catalog draws as a dimension
on the model. A measure that is a constant or is computed from several places has no `ends`.
"""

import importlib.util
import re
from pathlib import Path
from types import ModuleType

from light_cad.measure import Segment
from light_cad.parts import ROOT
from light_cad.projects import read_variant

CRITICAL_HEADING = re.compile(r"^(critical (measures|dimensions)|medidas cr[ií]ticas)\b", re.I)
PRINTS_HEADING = re.compile(r"^(prints|impresiones)$", re.I)
# One plain number, maybe prefixed by Ø / ≈ and followed by a parenthetical or "outer".
SPECIFIED_NUMBER = re.compile(
    r"^[Ø≈~\s]*(-?\d+(?:[.,]\d+)?)\s*(?:mm)?\s*(?:\(.*\)|outer)?\s*$", re.I
)
TOLERANCE_NUMBER = re.compile(r"±\s*(\d+(?:[.,]\d+)?)")
ISSUES_HEADING = re.compile(r"^(print issues|problemas de impresi[oó]n)$", re.I)
SLICER_HEADING = re.compile(r"^(slicer settings|ajustes del laminador)$", re.I)
SIDECAR = "spec_measures.py"
EPSILON = 1e-6  # mm, so 0.1 +/- 0.1 does not fail on float noise


def _cells(line: str) -> list[str]:
    parts = re.split(r"(?<!\\)\|", line.strip())
    return [part.strip() for part in parts[1:-1]]


def read_table(markdown: str, heading: re.Pattern) -> tuple[list[str], list[list[str]]] | None:
    """Header and rows of the first table under the first heading matching `heading`.

    None when the heading or its table is missing.
    """
    lines = markdown.splitlines()
    for index, line in enumerate(lines):
        match = re.match(r"#{2,4}\s+(.*?)\s*$", line)
        if not match or not heading.match(match.group(1)):
            continue
        table = []
        for following in lines[index + 1 :]:
            if following.startswith("|"):
                table.append(_cells(following))
            elif table:
                break
            elif following.startswith("#"):
                break
        rows = [row for row in table if not all(re.fullmatch(r":?-{3,}:?", c) for c in row)]
        if rows:
            return rows[0], rows[1:]
    return None


def _number(text: str) -> float:
    return float(text.replace(",", "."))


def _plain(cell: str) -> str:
    return re.sub(r"[*`]", "", cell).strip()


def critical_rows(markdown: str) -> list[dict]:
    """The README's critical-measures table as rows with parsed specified value and tolerance."""
    table = read_table(markdown, CRITICAL_HEADING)
    if table is None:
        return []
    header, body = table
    rows = []
    for cells in body:
        cells = cells + [""] * (3 - len(cells))
        value = SPECIFIED_NUMBER.match(_plain(cells[1]))
        tolerance = TOLERANCE_NUMBER.search(cells[2])
        rows.append(
            {
                "label": cells[0],
                "value": cells[1],
                "tolerance": cells[2],
                "note": " · ".join(cell for cell in cells[3:] if cell),
                "specified": _number(value.group(1)) if value else None,
                "tol": _number(tolerance.group(1)) if tolerance else None,
                "modelled": None,
                "ends": None,
                "delta": None,
                "status": None,
            }
        )
    return rows


def compare(
    rows: list[dict], modelled: dict[str, float], ends: dict[str, list] | None = None
) -> list[dict]:
    """Rows with the modelled value, its difference from the specified one and a verdict.

    `ends` ({label: [[x, y, z], [x, y, z]]}) are the measure's end points, kept on the row.

    Status: "ok" inside the tolerance, "off" outside it, "info" when there is a modelled value
    but nothing to compare it with (no single number or no tolerance in the README), and None
    when the row was not measured.
    """
    result = []
    for row in rows:
        row = dict(row)
        value = modelled.get(row["label"])
        if value is not None:
            row["modelled"] = round(float(value), 4)
            row["ends"] = (ends or {}).get(row["label"])
            if row["specified"] is None:
                row["status"] = "info"
            else:
                row["delta"] = round(row["modelled"] - row["specified"], 4)
                if row["tol"] is None:
                    row["status"] = "info"
                else:
                    row["status"] = "ok" if abs(row["delta"]) <= row["tol"] + EPSILON else "off"
        result.append(row)
    return result


def print_log(markdown: str) -> dict | None:
    """The README's print table: {"columns": [...], "rows": [[...]]} without empty rows.

    None when the README has no such table at all; `rows` is empty when nothing is logged yet.
    """
    table = read_table(markdown, PRINTS_HEADING)
    if table is None:
        return None
    header, body = table
    return {"columns": header, "rows": [row for row in body if any(cell for cell in row)]}


def _filled_table(markdown: str, heading: re.Pattern, required: tuple[int, ...]) -> dict | None:
    """{"columns", "rows"} of a README table, keeping rows with text in a `required` column.

    The template's placeholder rows (empty but for a "pending" result) are dropped. None when
    the README has no such table.
    """
    table = read_table(markdown, heading)
    if table is None:
        return None
    header, body = table
    rows = [row for row in body if any(i < len(row) and row[i] for i in required)]
    return {"columns": header, "rows": rows}


def print_issues(markdown: str) -> dict | None:
    """The README's "Print issues" table: {"columns": [...], "rows": [[...]]}.

    Rows with no date and no symptom (the template's empty row) are dropped. None when the
    README has no such table.
    """
    return _filled_table(markdown, ISSUES_HEADING, (0, 2))


def slicer_table(markdown: str) -> dict | None:
    """The README's "Slicer settings" table, without empty rows (None when it is missing)."""
    return _filled_table(markdown, SLICER_HEADING, (0, 1))


def unmatched(rows: list[dict], modelled: dict[str, float]) -> list[str]:
    """Measured labels that match no README row (a renamed row or a stale spec_measures.py)."""
    labels = {row["label"] for row in rows}
    return sorted(set(modelled) - labels)


def _piece_file(piece: str, filename: str, root: Path) -> Path:
    """Resolve `filename` inside `projects/<piece>/`, falling back to a variant's template."""
    projects_dir = root / "projects"
    direct = projects_dir / piece / filename
    if direct.is_file():
        return direct
    variant = read_variant(piece, projects_dir=projects_dir)
    if variant is not None:
        fallback = projects_dir / variant["template"] / filename
        if fallback.is_file():
            return fallback
    return direct


def load_measures(
    piece: str, part: ModuleType, shape, root: Path = ROOT
) -> tuple[dict[str, float], dict[str, list], str]:
    """Run the piece's spec_measures.py on a built part; returns (values, ends, error message).

    `modelled()` maps each row label to a number, a `measure.Segment` or a zero-argument function
    that returns either. Functions are run one by one: a measurement that cannot be taken
    (parameters changed so much that the probe misses the material) is left out and named in the
    error text, and the others still show. `ends` has the end points, rounded to 0.0001 mm, of
    the measures that gave a Segment.
    """
    path = _piece_file(piece, SIDECAR, root)
    if not path.is_file():
        return {}, {}, ""
    try:
        module_spec = importlib.util.spec_from_file_location(
            f"lc_{piece}_spec_measures".replace("/", "_").replace("-", "_"), path
        )
        module = importlib.util.module_from_spec(module_spec)
        module_spec.loader.exec_module(module)
        declared = module.modelled(part, shape)
    except Exception as error:  # a measuring failure must not hide the model
        return {}, {}, f"{type(error).__name__}: {error}"[:300]
    values, ends, failed = {}, {}, []
    for label, measure in declared.items():
        try:
            result = measure() if callable(measure) else measure
            if isinstance(result, Segment):
                ends[label] = [
                    [round(c, 4) for c in (point.X, point.Y, point.Z)]
                    for point in (result.start, result.end)
                ]
                result = result.length
            values[label] = result
        except Exception:
            failed.append(label)
    error = f"could not measure: {', '.join(failed)}" if failed else ""
    return values, ends, error


def load_modelled(
    piece: str, part: ModuleType, shape, root: Path = ROOT
) -> tuple[dict[str, float], str]:
    """`load_measures` without the end points: (values, error message)."""
    values, _, error = load_measures(piece, part, shape, root)
    return values, error


def dimensions(piece: str, part: ModuleType, shape, root: Path = ROOT) -> dict:
    """The dimensions panel for a built piece: rows, plus an error text if measuring failed."""
    readme = _piece_file(piece, "README.md", root)
    rows = critical_rows(readme.read_text(encoding="utf-8")) if readme.is_file() else []
    modelled, ends, error = load_measures(piece, part, shape, root)
    stray = unmatched(rows, modelled)
    if stray and not error:
        error = f"measures with no README row: {', '.join(stray)}"
    return {"rows": compare(rows, modelled, ends), "error": error}
