"""Review & validate: has this exact build been checked and accepted by the user?

Snapshots (`light_cad.versions`) record what a part looked like; the build
fingerprint (`light_cad.identity`) names one exact build (source + resolved
parameters + core version). This module ties them together: `validation_status`
reports whether the current build is the one the user last validated, what
changed since then, and a checklist (builds/inspect, critical measures,
warnings); `validate_piece` accepts the current build, pinning a snapshot and
recording the acceptance beside it.

The acceptance lives in `artifacts/versions/<piece>/validation.json` (outside
git, like the snapshots): timestamp, note, fingerprint, resolved parameters,
the inspect summary and critical-measure rows at acceptance time, the
checklist, and whether accepting needed an override. The validated snapshot
is pinned, so pruning never deletes what was accepted.

Accepting with warnings is allowed and recorded. Accepting when a blocking
check fails (inspect not ok, a critical measure outside its tolerance)
requires `override=True`; without it `validate_piece` raises
`ValidationRefused` carrying the report, and nothing is recorded.
"""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

from light_cad import spec
from light_cad.identity import build_identity
from light_cad.parts import ROOT, cache_builders, load_module, validate_request
from light_cad.plate import print_shapes
from light_cad.report import inspect_part
from light_cad.versions import (
    MAX_NOTE_LEN,
    VERSIONS_DIR,
    _atomic_write_text,
    _safe_piece_versions_dir,
    diff_versions,
    get_version,
    record_snapshot,
    update_version,
)

SCHEMA = "light-cad/validation@1"
POINTER_NAME = "validation.json"
MAX_DIFF_CHARS = 20000


class ValidationRefused(ValueError):
    """Accepting needs an explicit override; `report` holds the validation report."""

    def __init__(self, report: dict):
        failed = [item["label"] for item in report["checklist"] if item["status"] == "fail"]
        super().__init__(
            "validation refused: blocking checks failed ("
            + ", ".join(failed)
            + "); pass override=True to accept anyway"
        )
        self.report = report


def _pointer_path(piece: str, versions_dir: Path) -> Path:
    return _safe_piece_versions_dir(versions_dir, piece) / POINTER_NAME


def _read_pointer(piece: str, versions_dir: Path) -> dict | None:
    path = _pointer_path(piece, versions_dir)
    if not path.is_file() or path.is_symlink():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) and data.get("fingerprint") else None


def validation_state(
    piece: str,
    params: dict | None = None,
    *,
    projects_dir: Path | None = None,
    versions_dir: Path = VERSIONS_DIR,
) -> dict:
    """Cheap state only (no geometry built): fingerprint vs last validated.

    Returns {"piece", "state", "fingerprint", "validated"} where state is
    "never-validated", "changed-since-validated" or "validated". This is what
    a catalog grid badge needs; `validation_status` is the full report.
    """
    identity = build_identity(piece, params, projects_dir=projects_dir)
    pointer = _read_pointer(identity["piece"], versions_dir)
    if pointer is None:
        state = "never-validated"
    elif pointer["fingerprint"] == identity["fingerprint"]:
        state = "validated"
    else:
        state = "changed-since-validated"
    return {
        "piece": identity["piece"],
        "state": state,
        "fingerprint": identity["fingerprint"],
        "validated": pointer,
    }


def _inspect_summary(report: dict) -> dict:
    totals = report["totals"]
    return {
        "ok": report["ok"],
        "warnings": report["warnings"],
        "errors": report["errors"],
        "block_count": totals["block_count"],
        "solid_count": totals["solid_count"],
        "volume_mm3": totals["volume_mm3"],
        "bbox_size_mm": totals["bbox_mm"]["size"] if totals["bbox_mm"] else None,
    }


def _measure_rows(rows: list[dict]) -> list[dict]:
    """Critical-measure rows without dimension end points (stored/diffed form)."""
    return [
        {
            "label": row["label"],
            "specified": row["specified"],
            "tol": row["tol"],
            "modelled": row["modelled"],
            "delta": row["delta"],
            "status": row["status"],
        }
        for row in rows
    ]


def _checklist(inspect_summary: dict, rows: list[dict], spec_error: str) -> list[dict]:
    checklist = [
        {
            "id": "builds",
            "label": "Builds and inspects ok",
            "status": "pass" if inspect_summary["ok"] else "fail",
            "blocking": True,
            "detail": "; ".join(inspect_summary["errors"]),
        }
    ]
    measured = [row for row in rows if row["status"] is not None]
    off = [row for row in rows if row["status"] == "off"]
    if off:
        status, detail = "fail", "; ".join(
            f"{row['label']}: {row['modelled']} vs {row['specified']} ± {row['tol']}"
            for row in off
        )
    elif measured:
        status = "pass"
        detail = f"{len(measured)} of {len(rows)} critical measures modelled"
    else:
        status, detail = "unavailable", "no modelled critical measures to compare"
    checklist.append(
        {
            "id": "critical-measures",
            "label": "Critical measures within tolerance",
            "status": status,
            "blocking": True,
            "detail": detail,
        }
    )
    warnings = list(inspect_summary["warnings"])
    if spec_error:
        warnings.append(spec_error)
    checklist.append(
        {
            "id": "warnings",
            "label": "Print/inspect warnings",
            "status": "warn" if warnings else "pass",
            "blocking": False,
            "detail": "; ".join(warnings),
        }
    )
    return checklist


def _diff(pointer: dict | None, identity: dict, summary: dict, rows: list[dict],
          piece: str, projects_dir: Path | None, versions_dir: Path) -> dict | None:
    """What changed since the validated build; None when never validated."""
    if pointer is None:
        return None
    old_params = pointer.get("params", {})
    param_changes = [
        {"name": name, "before": old_params.get(name), "after": identity["params"].get(name)}
        for name in sorted(set(old_params) | set(identity["params"]))
        if old_params.get(name) != identity["params"].get(name)
    ]
    code = {"files": [], "diff": "", "truncated": False}
    version_id = pointer.get("version_id")
    if version_id:
        try:
            raw = diff_versions(
                piece,
                version_id,
                projects_dir=projects_dir or ROOT / "projects",
                versions_dir=versions_dir,
            )
        except (FileNotFoundError, ValueError, OSError):
            raw = {"files": {}}
        text = "\n".join(raw["files"].values())
        code = {
            "files": sorted(raw["files"]),
            "diff": text[:MAX_DIFF_CHARS],
            "truncated": len(text) > MAX_DIFF_CHARS,
        }
    old_rows = {row["label"]: row for row in pointer.get("measures", [])}
    measure_changes = [
        {
            "label": row["label"],
            "before": old_rows.get(row["label"], {}).get("modelled"),
            "after": row["modelled"],
            "status": row["status"],
        }
        for row in rows
        if old_rows.get(row["label"], {}).get("modelled") != row["modelled"]
    ]
    old_inspect = pointer.get("inspect", {})
    return {
        "params": param_changes,
        "code": code,
        "measures": measure_changes,
        "inspect": {
            "before": old_inspect,
            "after": summary,
            "volume_delta_mm3": (
                round(summary["volume_mm3"] - old_inspect["volume_mm3"], 3)
                if old_inspect.get("volume_mm3") is not None
                else None
            ),
        },
    }


def validation_status(
    piece: str,
    params: dict | None = None,
    *,
    projects_dir: Path | None = None,
    versions_dir: Path = VERSIONS_DIR,
) -> dict:
    """Full review report for the current build of `piece` (geometry is built).

    JSON-serialisable: state, identity, last validated record, diff since
    then (params, code, critical measures, inspect/volume), the checklist,
    and whether accepting is allowed outright or needs an override. Bad
    requests raise `RequestError`, as in `inspect_part`.
    """
    piece, applied = validate_request(piece, params or {}, projects_dir=projects_dir)
    identity = build_identity(piece, applied, projects_dir=projects_dir)
    pointer = _read_pointer(piece, versions_dir)
    if pointer is None:
        state = "never-validated"
    elif pointer["fingerprint"] == identity["fingerprint"]:
        state = "validated"
    else:
        state = "changed-since-validated"

    module = cache_builders(
        load_module(piece, overrides=applied or None, projects_dir=projects_dir)
    )
    report = inspect_part(print_shapes(module, piece))
    summary = _inspect_summary(report)
    root = Path(projects_dir).parent if projects_dir is not None else ROOT
    dimensions = spec.dimensions(piece, module, module.build(), root=root)
    rows = _measure_rows(dimensions["rows"])
    checklist = _checklist(summary, rows, dimensions["error"])
    requires_override = any(
        item["blocking"] and item["status"] == "fail" for item in checklist
    )
    return {
        "schema": SCHEMA,
        "piece": piece,
        "state": state,
        "identity": identity,
        "validated": pointer,
        "diff": _diff(pointer, identity, summary, rows, piece, projects_dir, versions_dir),
        "measures": rows,
        "inspect": summary,
        "checklist": checklist,
        "can_validate": not requires_override,
        "requires_override": requires_override,
    }


def validate_piece(
    piece: str,
    params: dict | None = None,
    note: str | None = None,
    *,
    override: bool = False,
    projects_dir: Path | None = None,
    versions_dir: Path = VERSIONS_DIR,
) -> dict:
    """Accept the current build of `piece` as validated; returns the report.

    Pins a snapshot of the source (source "validated"; parameter overrides are
    recorded in the acceptance, the snapshot holds the script as written) and
    writes the acceptance record. Warnings are recorded, not blocking. When a
    blocking check fails and `override` is False, raises `ValidationRefused`
    and records nothing; with `override=True` the acceptance is marked as an
    override. Re-validating the same build just refreshes note/timestamp.
    """
    if note is not None and not isinstance(note, str):
        raise ValueError("note must be a string")
    if not isinstance(override, bool):
        raise ValueError("override must be a boolean")
    clean_note = (note or "").strip()[:MAX_NOTE_LEN]

    report = validation_status(
        piece, params, projects_dir=projects_dir, versions_dir=versions_dir
    )
    if report["requires_override"] and not override:
        raise ValidationRefused(report)

    piece = report["piece"]
    projects = projects_dir or ROOT / "projects"
    meta = record_snapshot(
        piece,
        source="validated",
        note=clean_note,
        pinned=True,
        projects_dir=projects,
        versions_dir=versions_dir,
    )
    if not meta.get("pinned"):
        # Same source as the latest snapshot: pin that one instead of duplicating.
        meta = update_version(
            piece, meta["id"], note=clean_note or None, pinned=True,
            versions_dir=versions_dir,
        )
    pointer = {
        "schema": SCHEMA,
        "piece": piece,
        "version_id": meta["id"],
        "validated_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "note": clean_note,
        "fingerprint": report["identity"]["fingerprint"],
        "params": report["identity"]["params"],
        "core_version": report["identity"]["core_version"],
        "inspect": report["inspect"],
        "measures": report["measures"],
        "checklist": report["checklist"],
        "override": bool(override and report["requires_override"]),
    }
    path = _pointer_path(piece, versions_dir)
    path.parent.mkdir(parents=True, exist_ok=True)
    _atomic_write_text(path, json.dumps(pointer, ensure_ascii=False, indent=2) + "\n")

    accepted = validation_status(
        piece, params, projects_dir=projects_dir, versions_dir=versions_dir
    )
    accepted["snapshot"] = get_version(piece, meta["id"], versions_dir=versions_dir)
    return accepted
