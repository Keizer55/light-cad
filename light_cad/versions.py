"""Local per-part version snapshots in artifacts/versions/ (outside git)."""

from __future__ import annotations

import difflib
import hashlib
import json
import os
import re
import secrets
import shutil
import subprocess
import sys
from datetime import datetime
from pathlib import Path

from light_cad.projects import ProjectError, is_variant_dir, read_variant, validate_piece_id

ROOT = Path(__file__).resolve().parents[1]
VERSIONS_DIR = ROOT / "artifacts" / "versions"
DEFAULT_KEEP = 10
MAX_NOTE_LEN = 240
VALID_SOURCES = ("manual", "export", "slice", "catalog", "pre-restore", "validated")
VERSION_ID_RE = re.compile(r"^v\d{4}-\d{8}-\d{6}(?:-[0-9a-f]{4})?$")
PIECE_NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")
EXTRA_FILES = ("print.json", "README.md", "variant.json")


def _validate_piece_name(piece: object) -> str:
    """Validate a 1-segment standalone ID (`slug`) or 2-segment project ID (`project/part`)."""
    try:
        return validate_piece_id(piece)
    except ProjectError as error:
        raise ValueError(str(error)) from error


def _validate_version_id(version_id: object) -> str:
    """Validate that `version_id` matches the canonical snapshot directory format."""
    if not isinstance(version_id, str) or not VERSION_ID_RE.fullmatch(version_id):
        raise ValueError(f"invalid version_id: {version_id!r}")
    return version_id


def _safe_piece_versions_dir(versions_dir: Path, piece: str) -> Path:
    piece = _validate_piece_name(piece)
    storage_name = piece.replace("/", "__")
    base = versions_dir.resolve()
    target = (base / storage_name).resolve()
    if target.parent != base:
        raise ValueError(f"unsafe piece path: {piece!r}")
    return target


def _safe_version_dir(versions_dir: Path, piece: str, version_id: str) -> Path:
    piece_dir = _safe_piece_versions_dir(versions_dir, piece)
    version_id = _validate_version_id(version_id)
    target = (piece_dir / version_id).resolve()
    if target.parent != piece_dir:
        raise ValueError(f"unsafe version path: {version_id!r}")
    return target


def _atomic_write_text(path: Path, text: str) -> None:
    tmp = path.with_name(f".tmp-{path.name}-{secrets.token_hex(4)}")
    tmp.write_text(text, encoding="utf-8")
    os.replace(tmp, path)


def _atomic_write_bytes(path: Path, data: bytes) -> None:
    tmp = path.with_name(f".tmp-{path.name}-{secrets.token_hex(4)}")
    tmp.write_bytes(data)
    os.replace(tmp, path)


def _is_snapshot_filename(name: str) -> bool:
    if "/" in name or "\\" in name or name in ("", ".", ".."):
        return False
    return name.endswith(".py") or name in EXTRA_FILES


def _is_model_filename(name: str) -> bool:
    return name.endswith(".py") or name in ("print.json", "variant.json")


def collect_piece_files(
    piece: str, projects_dir: Path = ROOT / "projects"
) -> tuple[dict[str, bytes], str]:
    """Collect snapshot files (`*.py`, `print.json`, `README.md`, `variant.json`) and build script."""
    piece = _validate_piece_name(piece)
    folder = projects_dir / piece
    if not folder.is_dir() or folder.is_symlink():
        raise FileNotFoundError(f"piece folder not found: {piece}")

    variant = read_variant(piece, projects_dir=projects_dir)
    script_folder = (projects_dir / variant["template"]) if variant is not None else folder
    if not script_folder.is_dir() or script_folder.is_symlink():
        raise FileNotFoundError(f"template folder not found for {piece}: {script_folder.name}")

    files: dict[str, bytes] = {}
    build_scripts: list[str] = []
    for path in sorted(script_folder.iterdir(), key=lambda p: p.name):
        if path.is_symlink() or not path.is_file():
            continue
        if path.suffix == ".py":
            raw = path.read_bytes()
            files[path.name] = raw
            text = raw.decode("utf-8", errors="replace")
            if "def build(" in text:
                build_scripts.append(path.name)

    for extra in EXTRA_FILES:
        path = folder / extra
        if path.is_file() and not path.is_symlink():
            files[extra] = path.read_bytes()
        elif variant is not None and extra in ("print.json", "README.md"):
            fallback = script_folder / extra
            if fallback.is_file() and not fallback.is_symlink():
                files[extra] = fallback.read_bytes()

    if len(build_scripts) != 1:
        found = ", ".join(build_scripts) or "none"
        raise ValueError(f"expected one script with build() in {piece} (found: {found})")
    return files, build_scripts[0]


def model_fingerprint(files: dict[str, bytes]) -> str:
    """SHA-256 hex digest over model-defining files (`*.py`, `print.json`, `variant.json`).

    For `variant.json`, only `template` and `parameters` are hashed canonically so updating
    `name`, `notes`, or toggling `locked` does not invalidate the geometry hash.
    """
    hasher = hashlib.sha256()
    for name in sorted(files):
        if not _is_model_filename(name):
            continue
        data = files[name]
        if name == "variant.json":
            try:
                parsed = json.loads(data.decode("utf-8"))
                canonical = {
                    "template": parsed.get("template"),
                    "parameters": parsed.get("parameters", {}),
                }
                data = json.dumps(canonical, sort_keys=True, separators=(",", ":")).encode("utf-8")
            except (UnicodeDecodeError, ValueError, AttributeError):
                pass
        name_bytes = name.encode("utf-8")
        hasher.update(len(name_bytes).to_bytes(4, "big"))
        hasher.update(name_bytes)
        hasher.update(len(data).to_bytes(8, "big"))
        hasher.update(data)
    return hasher.hexdigest()


def current_model_hash(piece: str, projects_dir: Path = ROOT / "projects") -> str | None:
    """Return the model fingerprint of the current working copy of `piece`, or None."""
    try:
        files, _ = collect_piece_files(piece, projects_dir=projects_dir)
    except (ValueError, FileNotFoundError, OSError):
        return None
    return model_fingerprint(files)


def extract_params(source_bytes: bytes) -> tuple[dict[str, float | int], dict[str, str]]:
    """Extract uppercase numeric design parameters and units from a script without running it."""
    from light_cad.parts import _params_from_source

    try:
        source = source_bytes.decode("utf-8")
        found = _params_from_source(source)
    except (UnicodeDecodeError, SyntaxError):
        return {}, {}
    params = {param.name: param.default for param in found}
    units = {param.name: param.unit for param in found if param.unit}
    return params, units


def _extract_effective_params(
    files: dict[str, bytes], script_name: str
) -> tuple[dict[str, object], dict[str, str]]:
    """Extract template script params and overlay `variant.json` parameters when present."""
    params, units = extract_params(files[script_name])
    raw_variant = files.get("variant.json")
    if raw_variant:
        try:
            parsed = json.loads(raw_variant.decode("utf-8"))
            if isinstance(parsed, dict) and isinstance(parsed.get("parameters"), dict):
                params.update(parsed["parameters"])
        except (UnicodeDecodeError, ValueError, TypeError):
            pass
    return params, units


def param_diff(
    old_params: dict,
    new_params: dict,
    old_units: dict | None = None,
    new_units: dict | None = None,
) -> list[dict]:
    """Return sorted parameter differences between two snapshots."""
    old_u = old_units or {}
    new_u = new_units or {}
    diffs = []
    for name in sorted(set(old_params) | set(new_params)):
        before = old_params.get(name)
        after = new_params.get(name)
        if name not in old_params or name not in new_params or before != after:
            diffs.append(
                {
                    "name": name,
                    "before": before,
                    "after": after,
                    "unit": new_u.get(name) or old_u.get(name) or "",
                }
            )
    return diffs


def _git_head_short() -> str:
    try:
        done = subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"],
            cwd=ROOT,
            capture_output=True,
            text=True,
            timeout=2,
        )
    except (OSError, subprocess.SubprocessError):
        return ""
    return done.stdout.strip() if done.returncode == 0 else ""


def _read_meta(version_dir: Path) -> dict:
    meta_path = version_dir / "meta.json"
    return json.loads(meta_path.read_text(encoding="utf-8"))


def _read_snapshot_files(version_dir: Path) -> dict[str, bytes]:
    files_dir = version_dir / "files"
    if not files_dir.is_dir() or files_dir.is_symlink():
        raise FileNotFoundError(f"snapshot files missing in {version_dir}")
    files: dict[str, bytes] = {}
    for path in sorted(files_dir.iterdir(), key=lambda p: p.name):
        if path.is_symlink() or not path.is_file() or not _is_snapshot_filename(path.name):
            raise ValueError(f"unsafe file in snapshot {version_dir.name}: {path.name}")
        files[path.name] = path.read_bytes()
    return files


def list_versions(
    piece: str,
    *,
    versions_dir: Path = VERSIONS_DIR,
    projects_dir: Path | None = ROOT / "projects",
) -> list[dict]:
    """List snapshots for `piece`, newest first, annotated with `param_changes` and `is_current`."""
    piece_dir = _safe_piece_versions_dir(versions_dir, piece)
    if not piece_dir.is_dir():
        return []

    entries: list[dict] = []
    for child in piece_dir.iterdir():
        if child.is_symlink() or not child.is_dir():
            continue
        if not VERSION_ID_RE.fullmatch(child.name):
            continue
        meta_path = child / "meta.json"
        if not meta_path.is_file():
            continue
        try:
            meta = json.loads(meta_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if isinstance(meta, dict):
            entries.append(meta)

    entries.sort(
        key=lambda m: (int(m.get("rev", 0)), str(m.get("created_at", "")), str(m.get("id", ""))),
        reverse=True,
    )

    cur_hash = (
        current_model_hash(piece, projects_dir=projects_dir)
        if projects_dir is not None
        else None
    )
    for idx, entry in enumerate(entries):
        older = entries[idx + 1] if idx + 1 < len(entries) else None
        if older is None:
            entry["param_changes"] = []
        else:
            entry["param_changes"] = param_diff(
                older.get("params", {}),
                entry.get("params", {}),
                older.get("param_units"),
                entry.get("param_units"),
            )
        entry["is_current"] = bool(cur_hash and entry.get("model_hash") == cur_hash)
    return entries


def resolve_version_id(
    piece: str, ref: str, *, versions_dir: Path = VERSIONS_DIR
) -> str:
    """Resolve a version ID, shorthand (`v3`, `3`, `v0003`), or `latest` to a canonical ID."""
    _validate_piece_name(piece)
    if not isinstance(ref, str) or not ref.strip():
        raise ValueError("version reference must be non-empty")
    clean = ref.strip()
    entries = list_versions(piece, versions_dir=versions_dir, projects_dir=None)
    if not entries:
        raise FileNotFoundError(f"no versions recorded for {piece}")
    if clean.lower() == "latest":
        return entries[0]["id"]
    if VERSION_ID_RE.fullmatch(clean):
        for entry in entries:
            if entry.get("id") == clean:
                return clean
        raise FileNotFoundError(f"version {clean} not found for {piece}")
    match = re.fullmatch(r"[vV]?(\d+)", clean)
    if match:
        rev = int(match.group(1))
        for entry in entries:
            if int(entry.get("rev", -1)) == rev:
                return entry["id"]
        raise FileNotFoundError(f"version v{rev} not found for {piece}")
    raise ValueError(f"invalid version reference: {ref!r}")


def get_version(
    piece: str, version_id: str, *, versions_dir: Path = VERSIONS_DIR
) -> dict:
    """Return metadata for a single snapshot."""
    version_dir = _safe_version_dir(versions_dir, piece, version_id)
    if not (version_dir / "meta.json").is_file():
        raise FileNotFoundError(f"version {version_id} not found for {piece}")
    return _read_meta(version_dir)


def update_version(
    piece: str,
    version_id: str,
    *,
    note: str | None = None,
    pinned: bool | None = None,
    versions_dir: Path = VERSIONS_DIR,
) -> dict:
    """Update `note` and/or `pinned` on an existing snapshot."""
    version_dir = _safe_version_dir(versions_dir, piece, version_id)
    meta_path = version_dir / "meta.json"
    if not meta_path.is_file():
        raise FileNotFoundError(f"version {version_id} not found for {piece}")
    meta = _read_meta(version_dir)
    if note is not None:
        if not isinstance(note, str):
            raise ValueError("note must be a string")
        meta["note"] = note.strip()[:MAX_NOTE_LEN]
    if pinned is not None:
        if not isinstance(pinned, bool):
            raise ValueError("pinned must be a boolean")
        meta["pinned"] = pinned
    _atomic_write_text(meta_path, json.dumps(meta, ensure_ascii=False, indent=2) + "\n")
    return meta


def delete_version(
    piece: str, version_id: str, *, versions_dir: Path = VERSIONS_DIR
) -> None:
    """Delete a snapshot directory."""
    version_dir = _safe_version_dir(versions_dir, piece, version_id)
    if not version_dir.is_dir():
        raise FileNotFoundError(f"version {version_id} not found for {piece}")
    shutil.rmtree(version_dir)


def prune_versions(
    piece: str, *, keep: int = DEFAULT_KEEP, versions_dir: Path = VERSIONS_DIR
) -> list[str]:
    """Delete oldest unpinned snapshots beyond `keep`, preserving all pinned snapshots."""
    if keep < 0:
        raise ValueError("keep must be >= 0")
    entries = list_versions(piece, versions_dir=versions_dir, projects_dir=None)
    unpinned = [entry for entry in entries if not entry.get("pinned")]
    removed: list[str] = []
    for old in unpinned[keep:]:
        vid = old["id"]
        version_dir = _safe_version_dir(versions_dir, piece, vid)
        if version_dir.is_dir():
            shutil.rmtree(version_dir)
            removed.append(vid)
    return removed


def record_snapshot(
    piece: str,
    source: str = "manual",
    note: str = "",
    pinned: bool = False,
    *,
    keep: int = DEFAULT_KEEP,
    force: bool = False,
    projects_dir: Path = ROOT / "projects",
    versions_dir: Path = VERSIONS_DIR,
) -> dict:
    """Capture a local snapshot of `piece` unless its model hash matches the latest snapshot."""
    piece = _validate_piece_name(piece)
    if source not in VALID_SOURCES:
        raise ValueError(f"invalid source {source!r}; expected one of {VALID_SOURCES}")
    if not isinstance(note, str):
        raise ValueError("note must be a string")
    clean_note = note.strip()[:MAX_NOTE_LEN]
    if not isinstance(pinned, bool):
        raise ValueError("pinned must be a boolean")

    files, script_name = collect_piece_files(piece, projects_dir=projects_dir)
    model_hash = model_fingerprint(files)
    params, param_units = _extract_effective_params(files, script_name)

    existing = list_versions(piece, versions_dir=versions_dir, projects_dir=None)
    if existing and existing[0].get("model_hash") == model_hash and not force:
        latest = existing[0]
        if source == "manual" and (clean_note or pinned):
            latest_dir = _safe_version_dir(versions_dir, piece, latest["id"])
            if "README.md" in files:
                readme_dest = latest_dir / "files" / "README.md"
                readme_dest.parent.mkdir(parents=True, exist_ok=True)
                _atomic_write_bytes(readme_dest, files["README.md"])
            meta = _read_meta(latest_dir)
            if clean_note:
                meta["note"] = clean_note
            if pinned:
                meta["pinned"] = True
            if "README.md" in files and "README.md" not in meta.get("files", []):
                meta["files"] = sorted([*meta.get("files", []), "README.md"])
            _atomic_write_text(
                latest_dir / "meta.json", json.dumps(meta, ensure_ascii=False, indent=2) + "\n"
            )
            return {**meta, "created": False, "updated": True}
        return {**latest, "created": False, "updated": False}

    piece_dir = _safe_piece_versions_dir(versions_dir, piece)
    piece_dir.mkdir(parents=True, exist_ok=True)
    state_path = piece_dir / "state.json"
    state_next = 1
    if state_path.is_file():
        try:
            state_next = int(json.loads(state_path.read_text(encoding="utf-8")).get("next_rev", 1))
        except (OSError, ValueError, TypeError):
            state_next = 1
    rev = max(state_next, max((int(v.get("rev", 0)) for v in existing), default=0) + 1, 1)

    now = datetime.now().astimezone()
    version_id = f"v{rev:04d}-{now.strftime('%Y%m%d-%H%M%S')}"
    if (piece_dir / version_id).exists():
        version_id = f"{version_id}-{secrets.token_hex(2)}"

    meta = {
        "id": version_id,
        "rev": rev,
        "piece": piece,
        "created_at": now.isoformat(timespec="seconds"),
        "source": source,
        "note": clean_note,
        "pinned": pinned,
        "model_hash": model_hash,
        "git_commit": _git_head_short(),
        "script": script_name,
        "files": sorted(files),
        "params": params,
        "param_units": param_units,
    }

    stage_dir = piece_dir / f".tmp-{version_id}-{secrets.token_hex(4)}"
    if stage_dir.exists():
        shutil.rmtree(stage_dir)
    files_dir = stage_dir / "files"
    files_dir.mkdir(parents=True, exist_ok=True)
    try:
        for name, data in files.items():
            (files_dir / name).write_bytes(data)
        (stage_dir / "meta.json").write_text(
            json.dumps(meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
        stage_dir.rename(piece_dir / version_id)
    except Exception:
        shutil.rmtree(stage_dir, ignore_errors=True)
        raise

    _atomic_write_text(state_path, json.dumps({"next_rev": rev + 1}, indent=2) + "\n")
    prune_versions(piece, keep=keep, versions_dir=versions_dir)
    return {**meta, "created": True, "updated": False}


def diff_versions(
    piece: str,
    version_a: str,
    version_b: str | None = None,
    *,
    projects_dir: Path = ROOT / "projects",
    versions_dir: Path = VERSIONS_DIR,
) -> dict:
    """Compare parameters and model files between `version_a` and `version_b` (or working copy)."""
    dir_a = _safe_version_dir(versions_dir, piece, version_a)
    if not (dir_a / "meta.json").is_file():
        raise FileNotFoundError(f"version {version_a} not found for {piece}")
    meta_a = _read_meta(dir_a)
    files_a = _read_snapshot_files(dir_a)
    params_a = meta_a.get("params", {})
    units_a = meta_a.get("param_units", {})

    if version_b is None:
        files_b, script_b = collect_piece_files(piece, projects_dir=projects_dir)
        params_b, units_b = _extract_effective_params(files_b, script_b)
        to_label = "current"
    else:
        dir_b = _safe_version_dir(versions_dir, piece, version_b)
        if not (dir_b / "meta.json").is_file():
            raise FileNotFoundError(f"version {version_b} not found for {piece}")
        meta_b = _read_meta(dir_b)
        files_b = _read_snapshot_files(dir_b)
        params_b = meta_b.get("params", {})
        units_b = meta_b.get("param_units", {})
        to_label = version_b

    params = param_diff(params_a, params_b, units_a, units_b)
    file_diffs: dict[str, str] = {}
    all_names = sorted(
        name for name in (set(files_a) | set(files_b)) if _is_model_filename(name)
    )
    for name in all_names:
        raw_a = files_a.get(name)
        raw_b = files_b.get(name)
        if raw_a == raw_b:
            continue
        lines_a = raw_a.decode("utf-8", errors="replace").splitlines(keepends=True) if raw_a else []
        lines_b = raw_b.decode("utf-8", errors="replace").splitlines(keepends=True) if raw_b else []
        diff_lines = list(
            difflib.unified_diff(
                lines_a,
                lines_b,
                fromfile=f"{version_a}/{name}",
                tofile=f"{to_label}/{name}",
            )
        )
        file_diffs[name] = "".join(diff_lines)

    return {
        "piece": piece,
        "from": version_a,
        "to": to_label,
        "params": params,
        "files": file_diffs,
    }


def restore_version(
    piece: str,
    version_id: str,
    *,
    include_readme: bool = False,
    backup: bool = True,
    projects_dir: Path = ROOT / "projects",
    versions_dir: Path = VERSIONS_DIR,
) -> dict:
    """Restore model files of `version_id` into `projects/<piece>/` with pre-restore backup."""
    piece = _validate_piece_name(piece)
    version_dir = _safe_version_dir(versions_dir, piece, version_id)
    if not (version_dir / "meta.json").is_file():
        raise FileNotFoundError(f"version {version_id} not found for {piece}")

    files = _read_snapshot_files(version_dir)
    target_dir = projects_dir / piece
    if not target_dir.is_dir() or target_dir.is_symlink():
        raise FileNotFoundError(f"piece folder not found: {piece}")

    is_variant = is_variant_dir(target_dir)
    if is_variant:
        to_restore = {
            name: data
            for name, data in files.items()
            if name in ("variant.json", "print.json") or (include_readme and name == "README.md")
        }
        if "variant.json" not in to_restore:
            raise ValueError(f"snapshot {version_id} contains no variant.json")
    else:
        to_restore = {
            name: data
            for name, data in files.items()
            if _is_model_filename(name) or (include_readme and name == "README.md")
        }
        if not any(name.endswith(".py") for name in to_restore):
            raise ValueError(f"snapshot {version_id} contains no Python scripts")

    backup_id: str | None = None
    if backup:
        backup_meta = record_snapshot(
            piece,
            source="pre-restore",
            note=f"Auto-backup before restoring {version_id}",
            projects_dir=projects_dir,
            versions_dir=versions_dir,
        )
        backup_id = backup_meta["id"]

    if not is_variant:
        for existing in sorted(target_dir.iterdir(), key=lambda p: p.name):
            if existing.is_symlink() or not existing.is_file():
                continue
            if _is_model_filename(existing.name) and existing.name not in to_restore:
                existing.unlink()

    for name, data in sorted(to_restore.items()):
        _atomic_write_bytes(target_dir / name, data)

    return {
        "piece": piece,
        "restored": version_id,
        "backup_id": backup_id,
        "files": sorted(to_restore),
    }


def load_version_module(
    piece: str, version_id: str, *, versions_dir: Path = VERSIONS_DIR
):
    """Load the build script from a stored snapshot without modifying the working tree."""
    import importlib.util

    version_dir = _safe_version_dir(versions_dir, piece, version_id)
    meta_path = version_dir / "meta.json"
    if not meta_path.is_file():
        raise FileNotFoundError(f"version {version_id} not found for {piece}")
    meta = _read_meta(version_dir)
    script_name = meta.get("script", "")
    if (
        not isinstance(script_name, str)
        or not script_name.endswith(".py")
        or "/" in script_name
        or "\\" in script_name
    ):
        raise ValueError(f"invalid script name in snapshot {version_id}: {script_name!r}")

    files_dir = (version_dir / "files").resolve()
    script_path = (files_dir / script_name).resolve()
    if script_path.parent != files_dir or script_path.is_symlink() or not script_path.is_file():
        raise FileNotFoundError(f"snapshot script missing: {script_path}")

    mod_name = f"lc_ver_{piece}_{version_id}_{script_path.stem}".replace("/", "_").replace("-", "_")
    spec = importlib.util.spec_from_file_location(mod_name, script_path)
    if spec is None or spec.loader is None:
        raise ImportError(f"could not load module spec from {script_path}")
    module = importlib.util.module_from_spec(spec)
    sys.path.insert(0, str(files_dir))
    try:
        spec.loader.exec_module(module)
    finally:
        if sys.path and sys.path[0] == str(files_dir):
            sys.path.pop(0)
    return module
