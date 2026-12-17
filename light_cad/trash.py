"""A trash bin for parts: move `projects/<part>/` out of the catalog and back, never `rm`.

The catalog's «Eliminar» action (`POST /api/trash`) calls `trash_piece`; the trash view calls
`list_trash`, `restore_piece` and `empty_trash`. Parts that are not versioned (the gitignored
`lotus11-rear-wheel`, `lamp-fit-sample`) exist only on disk, so deleting them is not undoable with
git: the trash keeps them whole.

Layout (outside git, under `artifacts/`):

    artifacts/trash/<slug>-<YYYYmmdd-HHMMSS>[-<n>]/
        meta.json    {"piece": <slug>, "trashed_at": <ISO 8601 UTC>}
        piece/       the folder exactly as it was

Rules, all enforced here and not by the callers:

- the only way a part is deleted for good is `empty_trash`; `trash_piece` and `restore_piece` only
  rename folders (`os.rename`, which fails instead of overwriting; across drives a copy that is
  checked before the source goes);
- a part name must match `PIECE_RE` (no separator, no dot, so no path can come out of it), must
  not start with `_` or `.` (`_template`, drafts being written), must be a real folder (not a link)
  directly under `projects_dir` and must look like a part: a README.md or a script with build();
- `restore_piece` takes an entry id that must match `ENTRY_RE`, whose `meta.json` names the same
  part, and refuses with `TrashError(409)` when `projects/<part>/` already exists;
- `empty_trash` only removes folders directly under `trash_dir` whose name matches `ENTRY_RE`
  and that are not links.
"""

import json
import os
import re
import shutil
import stat
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PROJECTS_DIR = ROOT / "projects"
TRASH_DIR = ROOT / "artifacts" / "trash"

PIECE_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,79}")
ENTRY_RE = re.compile(r"([A-Za-z0-9][A-Za-z0-9_-]{0,79})-(\d{8}-\d{6})(?:-(\d{1,3}))?")
PIECE_SUBDIR = "piece"
META_NAME = "meta.json"
MAX_SAME_SECOND = 100


class TrashError(ValueError):
    """A request that must be refused; `status` is the HTTP code to answer with."""

    def __init__(self, message: str, status: int = 400):
        super().__init__(message)
        self.status = status


def _is_real_dir(path: Path) -> bool:
    """A folder that is not a symlink or a Windows junction."""
    return path.is_dir() and not (path.is_symlink() or path.is_junction())


def _looks_like_a_part(folder: Path) -> bool:
    if (folder / "README.md").is_file():
        return True
    return any(
        "def build(" in path.read_text(encoding="utf-8", errors="replace")
        for path in folder.glob("*.py")
    )


def _piece_name(piece: object) -> str:
    hidden = isinstance(piece, str) and piece[:1] in ("_", ".")
    if hidden and PIECE_RE.fullmatch(piece[1:] or "-"):
        raise TrashError("the template and hidden folders are not parts", 403)
    if not isinstance(piece, str) or not PIECE_RE.fullmatch(piece):
        raise TrashError("invalid piece name", 400)
    return piece


def _entry_id(entry_id: object) -> re.Match:
    match = ENTRY_RE.fullmatch(entry_id) if isinstance(entry_id, str) else None
    if match is None:
        raise TrashError("invalid trash entry id", 400)
    return match


def _stats(folder: Path) -> tuple[int, int]:
    files = size = 0
    for path in folder.rglob("*"):
        if path.is_file() and not path.is_symlink():
            files += 1
            size += path.stat().st_size
    return files, size


def _move(source: Path, target: Path) -> None:
    """Rename `source` to `target`, which must not exist; never overwrites."""
    try:
        os.rename(source, target)  # atomic on one drive; fails if target exists on Windows
        return
    except FileExistsError as error:
        raise TrashError("the destination already exists", 409) from error
    except OSError:
        if target.exists():
            raise TrashError("the destination already exists", 409) from None
    # Another drive: copy, check the copy is complete, then remove the source.
    try:
        shutil.copytree(source, target, symlinks=True)
        if _stats(source) != _stats(target):
            raise OSError("the copy does not match the original")
    except OSError as error:
        shutil.rmtree(target, ignore_errors=True)
        raise TrashError(f"could not move the folder: {error}", 500) from error
    _remove_tree(source)


def _remove_tree(path: Path) -> None:
    def make_writable(function, failed, _info):  # read-only files (git objects) on Windows
        os.chmod(failed, stat.S_IWRITE)
        function(failed)

    shutil.rmtree(path, onexc=make_writable)


def trash_piece(
    piece: object,
    projects_dir: Path = PROJECTS_DIR,
    trash_dir: Path = TRASH_DIR,
    now: datetime | None = None,
) -> dict:
    """Move `projects_dir/<piece>/` into the trash; returns the new entry."""
    piece = _piece_name(piece)
    folder = Path(projects_dir) / piece
    if not _is_real_dir(folder):
        raise TrashError("unknown piece", 404)
    if not _looks_like_a_part(folder):
        raise TrashError("that folder is not a part (no README.md and no build script)", 403)
    when = (now or datetime.now(UTC)).astimezone(UTC)
    stamp = when.strftime("%Y%m%d-%H%M%S")
    trash_dir = Path(trash_dir)
    trash_dir.mkdir(parents=True, exist_ok=True)
    for attempt in range(MAX_SAME_SECOND):
        entry_id = f"{piece}-{stamp}" + (f"-{attempt}" if attempt else "")
        entry = trash_dir / entry_id
        try:
            entry.mkdir()
        except FileExistsError:
            continue
        break
    else:
        raise TrashError("too many trashed copies in the same second", 429)
    try:
        meta = {"piece": piece, "trashed_at": when.isoformat(timespec="seconds")}
        (entry / META_NAME).write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")
        _move(folder, entry / PIECE_SUBDIR)
    except BaseException:
        shutil.rmtree(entry, ignore_errors=True)  # holds only the meta we just wrote
        raise
    return _describe(entry)


def _describe(entry: Path) -> dict:
    match = ENTRY_RE.fullmatch(entry.name)
    meta = {}
    try:
        loaded = json.loads((entry / META_NAME).read_text(encoding="utf-8"))
        if isinstance(loaded, dict):
            meta = loaded
    except (OSError, ValueError):
        pass
    folder = entry / PIECE_SUBDIR
    files, size = _stats(folder) if _is_real_dir(folder) else (0, 0)
    return {
        "id": entry.name,
        "piece": match.group(1),
        "trashed_at": meta.get("trashed_at") if isinstance(meta.get("trashed_at"), str) else None,
        "files": files,
        "bytes": size,
    }


def _entries(trash_dir: Path) -> list[Path]:
    trash_dir = Path(trash_dir)
    if not trash_dir.is_dir():
        return []
    return sorted(
        path
        for path in trash_dir.iterdir()
        if ENTRY_RE.fullmatch(path.name) and _is_real_dir(path)
    )


def list_trash(trash_dir: Path = TRASH_DIR) -> list[dict]:
    """The trashed parts, newest first."""
    items = [_describe(entry) for entry in _entries(trash_dir)]
    return sorted(items, key=lambda item: (item["trashed_at"] or "", item["id"]), reverse=True)


def restore_piece(
    entry_id: object,
    projects_dir: Path = PROJECTS_DIR,
    trash_dir: Path = TRASH_DIR,
) -> dict:
    """Move a trashed part back to `projects_dir/<piece>/`; never overwrites a folder."""
    match = _entry_id(entry_id)
    piece = _piece_name(match.group(1))
    entry = Path(trash_dir) / entry_id
    folder = entry / PIECE_SUBDIR
    if not _is_real_dir(entry) or not _is_real_dir(folder):
        raise TrashError("not in the trash", 404)
    try:
        named = json.loads((entry / META_NAME).read_text(encoding="utf-8")).get("piece")
    except (OSError, ValueError, AttributeError):
        named = None
    if named != piece:
        raise TrashError("the trash entry is damaged (its meta.json does not match)", 422)
    target = Path(projects_dir) / piece
    if target.exists() or target.is_symlink():
        raise TrashError(f"projects/{piece}/ already exists; rename or move it first", 409)
    _move(folder, target)
    shutil.rmtree(entry, ignore_errors=True)  # only the meta.json is left
    return {"piece": piece, "id": entry_id}


def empty_trash(trash_dir: Path = TRASH_DIR) -> dict:
    """Delete every trashed part for good. The only permanent deletion of a part."""
    removed = 0
    for entry in _entries(trash_dir):
        _remove_tree(entry)
        removed += 1
    return {"removed": removed}
