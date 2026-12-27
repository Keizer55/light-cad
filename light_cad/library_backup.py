"""Back up the whole part library to one ZIP and restore it (decision in card T14).

Layout of the ZIP (`light-cad/library-backup@1`):

    backup.json                     schema, date, folders, size and SHA-256 of every file
    projects/<folder>/**            every part, draft and project container (not `_template`)
    versions/<piece>/**             local snapshots (artifacts/versions/) of those parts
    tests/test_<piece>.py           their tests, when they exist

Hidden entries, `__pycache__`, `*.pyc`, links and junctions are never exported, nor is
`exports/` unless asked for. The ZIP holds no absolute path, user name or machine name of its own.

The ZIP given to `inspect_backup` and `restore_library` is untrusted: every entry is checked and
hashed before anything is written, and restoring never overwrites, merges or deletes an existing
file (a folder that differs is restored under a new name). Nothing is imported, run or built.

Standard library only; this module does not import build123d.
"""

import contextlib
import hashlib
import json
import os
import re
import secrets
import shutil
import stat
import struct
import time
import zipfile
import zlib
from datetime import UTC, datetime
from pathlib import Path

from light_cad import __version__
from light_cad.projects import PROJECT_FILE, VARIANT_FILE
from light_cad.stock import (
    MAX_FILE_BYTES as MAX_STOCK_BYTES,
)
from light_cad.stock import (
    MAX_ITEMS as MAX_STOCK_ITEMS,
)
from light_cad.stock import (
    SCHEMA as STOCK_SCHEMA,
)
from light_cad.stock import (
    StockError,
    _is_link,
    validate_restore_item,
)
from light_cad.stock import (
    _read_store as _read_stock_store,
)
from light_cad.stock import (
    _write_store as _write_stock_store,
)
from light_cad.trash import _is_real_dir

ROOT = Path(__file__).resolve().parents[1]
PROJECTS_DIR = ROOT / "projects"
VERSIONS_DIR = ROOT / "artifacts" / "versions"
TESTS_DIR = ROOT / "tests"
BACKUPS_DIR = ROOT / "artifacts" / "backups"

SCHEMA = "light-cad/library-backup@1"
MANIFEST = "backup.json"
TEMPLATE_FOLDER = "_template"
KINDS = ("part", "draft", "project")

MAX_ENTRIES = 20_000  # entries in the ZIP, backup.json included
MAX_TOTAL_BYTES = 1024**3  # decompressed, all entries together
MAX_FILE_BYTES = 200 * 1024**2  # decompressed, one entry
MAX_DIRECTORY_BYTES = 16 * 1024**2  # the ZIP's central directory, read into memory by zipfile
MAX_MANIFEST_BYTES = 16 * 1024**2
MAX_VARIANT_BYTES = 1024**2
MAX_PATH_CHARS = 400
CHUNK = 1024**2

# The same device names as light_cad.newpiece.WINDOWS_RESERVED (not imported: it needs Pillow),
# plus the console pair and the superscript digits Windows also refuses.
WINDOWS_RESERVED = frozenset(
    {"con", "prn", "aux", "nul", "conin$", "conout$"}
    | {f"{stem}{n}" for stem in ("com", "lpt") for n in [*range(10), "¹", "²", "³"]}
)
_BAD_CHARS = re.compile(r'[\x00-\x1f\x7f-\x9f<>:"|?*\\\ud800-\udfff]')
_TEST_NAME = re.compile(r"test_[^/]+\.py")
_SHA = re.compile(r"[0-9a-f]{64}")
_ZIP_ERRORS = (
    zipfile.BadZipFile,
    zipfile.LargeZipFile,
    zlib.error,
    struct.error,
    EOFError,
    NotImplementedError,
    UnicodeError,
    RuntimeError,
)


class BackupError(ValueError):
    """A backup that cannot be made or a ZIP that is refused (`status` = HTTP code)."""

    def __init__(self, message: str, status: int = 400):
        super().__init__(message)
        self.status = status


def _short(name: str) -> str:
    return repr(name if len(name) <= 120 else name[:117] + "...")


def _check_path(name: str) -> list[str]:
    """The segments of a relative `/` path that is safe to create on Windows and elsewhere."""
    if not name or len(name) > MAX_PATH_CHARS or _BAD_CHARS.search(name):
        raise BackupError(f"unsafe path in the backup: {_short(name)}")
    segments = name.split("/")
    for segment in segments:
        if (
            not segment  # leading, trailing or doubled slash
            or segment.startswith(".")  # hidden, "." and ".."
            or segment.endswith((".", " "))
            or len(segment) > 200
            or segment.split(".")[0].rstrip(" ").casefold() in WINDOWS_RESERVED
            or segment.casefold() == "__pycache__"
            or segment.casefold().endswith(".pyc")
        ):
            raise BackupError(f"unsafe path in the backup: {_short(name)}")
    return segments


def _test_name(piece: str) -> str:
    return "test_" + piece.replace("-", "_").replace("/", "_") + ".py"


def _looks_like_script_folder(folder: Path) -> bool:
    for path in folder.glob("*.py"):
        if path.is_symlink() or not path.is_file():
            continue
        if "def build(" in path.read_text(encoding="utf-8", errors="replace"):
            return True
    return False


def _walk(folder: Path, *, exports: bool | None, prefix: tuple[str, ...] = ()):
    """(segments, path) of the files of `folder` that a backup holds, sorted.

    `exports` False leaves out the `exports/` of a part (or of a part inside a project); None
    means the folder is not under projects/ and no name is special.
    """
    for entry in sorted(folder.iterdir(), key=lambda p: p.name):
        name = entry.name
        if name.startswith(".") or name.casefold() == "__pycache__":
            continue
        if entry.is_symlink() or entry.is_junction():
            continue
        if entry.is_dir():
            if (
                exports is False
                and name.casefold() == "exports"
                and len(prefix) <= 1
                and not (entry / VARIANT_FILE).is_file()
                and not _looks_like_script_folder(entry)
            ):
                continue
            yield from _walk(entry, exports=exports, prefix=(*prefix, name))
        elif entry.is_file() and not name.casefold().endswith(".pyc"):
            yield (*prefix, name), entry


def _hash_file(path: Path) -> tuple[int, str]:
    digest, size = hashlib.sha256(), 0
    with path.open("rb") as handle:
        while chunk := handle.read(CHUNK):
            digest.update(chunk)
            size += len(chunk)
    return size, digest.hexdigest()


def _kind(folder: Path) -> str:
    if _looks_like_script_folder(folder):
        return "part"
    return "project" if (folder / PROJECT_FILE).is_file() else "draft"


# ---- export ----


def _collect(
    projects_dir: Path,
    versions_dir: Path,
    tests_dir: Path,
    exports: bool,
    stock_file: Path | None = None,
):
    """([(zip name, path)], [{"name", "kind"}]) of everything a backup holds."""
    entries: list[tuple[str, Path]] = []
    folders: list[dict] = []
    pieces: list[str] = []
    for folder in sorted(projects_dir.iterdir(), key=lambda p: p.name):
        name = folder.name
        if name.startswith(".") or name.casefold() in (TEMPLATE_FOLDER, "__pycache__"):
            continue
        if not _is_real_dir(folder):
            continue
        files = list(_walk(folder, exports=exports))
        if not files:
            continue
        entries += [("/".join(("projects", name, *rel)), path) for rel, path in files]
        kind = _kind(folder)
        folders.append({"name": name, "kind": kind})
        pieces.append(name)
        if kind == "project":
            pieces += [
                f"{name}/{child.name}"
                for child in sorted(folder.iterdir(), key=lambda p: p.name)
                if _is_real_dir(child) and not child.name.startswith((".", "_"))
            ]
    seen: set[str] = set()
    for piece in pieces:
        storage = piece.replace("/", "__")
        history = versions_dir / storage
        if storage.casefold() not in seen and _is_real_dir(history):
            seen.add(storage.casefold())
            entries += [
                ("/".join(("versions", storage, *rel)), path)
                for rel, path in _walk(history, exports=None)
            ]
        test = tests_dir / _test_name(piece)
        key = f"tests/{test.name}".casefold()
        if key not in seen and test.is_file() and not test.is_symlink():
            seen.add(key)
            entries.append((f"tests/{test.name}", test))
    if stock_file is not None and stock_file.is_file() and not _is_link(stock_file):
        entries.append(("stock.json", stock_file))
    return entries, folders


def _zip_info(name: str, mtime: float) -> zipfile.ZipInfo:
    when = time.gmtime(max(mtime, 315_619_200))  # ZIP dates start in 1980
    info = zipfile.ZipInfo(name, date_time=when[:6])
    info.compress_type = zipfile.ZIP_DEFLATED
    info.external_attr = (stat.S_IFREG | 0o644) << 16
    return info


def _write_zip(handle, entries, folders, exports: bool) -> dict:
    total = 0
    files = []
    with zipfile.ZipFile(handle, "w") as archive:
        for name, path in entries:
            info = _zip_info(name, path.stat().st_mtime)
            digest, size = hashlib.sha256(), 0
            with path.open("rb") as source, archive.open(info, "w") as target:
                while chunk := source.read(CHUNK):
                    size += len(chunk)
                    total += len(chunk)
                    if size > MAX_FILE_BYTES:
                        raise BackupError(f"{_short(name)} is larger than the 200 MiB limit", 413)
                    if total > MAX_TOTAL_BYTES:
                        raise BackupError("the library is larger than the 1 GiB limit", 413)
                    digest.update(chunk)
                    target.write(chunk)
            files.append({"path": name, "size": size, "sha256": digest.hexdigest()})
        manifest = {
            "schema": SCHEMA,
            "created_at": datetime.now(UTC).replace(microsecond=0).isoformat(),
            "light_cad": __version__,
            "exports": exports,
            "folders": folders,
            "files": files,
        }
        data = json.dumps(manifest, ensure_ascii=False, indent=1).encode("utf-8")
        if total + len(data) > MAX_TOTAL_BYTES or len(data) > MAX_MANIFEST_BYTES:
            raise BackupError("the library is larger than the backup limits", 413)
        archive.writestr(_zip_info(MANIFEST, time.time()), data)
    return manifest


def export_library(
    target,
    *,
    exports: bool = False,
    projects_dir: Path = PROJECTS_DIR,
    versions_dir: Path = VERSIONS_DIR,
    tests_dir: Path = TESTS_DIR,
    stock_file: Path | None = None,
) -> dict:
    """Write the backup ZIP to `target` (a path or a binary file object); returns its summary.

    A path is written through a hidden temporary file, so a failure leaves nothing behind.
    """
    projects_dir = Path(projects_dir)
    if not projects_dir.is_dir():
        raise BackupError("the projects folder does not exist", 500)
    resolved_stock = projects_dir.parent / "stock.json" if stock_file is None else Path(stock_file)
    try:
        entries, folders = _collect(
            projects_dir, Path(versions_dir), Path(tests_dir), exports, resolved_stock
        )
        if len(entries) + 1 > MAX_ENTRIES:
            raise BackupError(f"more than {MAX_ENTRIES} files to back up", 413)
        _check_tree([name for name, _ in entries])  # never write a ZIP restore would refuse
        if hasattr(target, "write"):
            manifest = _write_zip(target, entries, folders, exports)
        else:
            path = Path(target)
            path.parent.mkdir(parents=True, exist_ok=True)
            temp = path.with_name(f".tmp-{secrets.token_hex(6)}.zip")
            try:
                with temp.open("xb") as handle:
                    manifest = _write_zip(handle, entries, folders, exports)
                os.replace(temp, path)
            finally:
                temp.unlink(missing_ok=True)
    except OSError as error:
        raise BackupError(f"could not write the backup: {error.strerror or error}", 500) from error
    return {
        "created_at": manifest["created_at"],
        "folders": folders,
        "files": len(manifest["files"]),
        "bytes": sum(item["size"] for item in manifest["files"]),
    }


# ---- validation ----


def _check_tree(names: list[str]) -> None:
    """Every name is safe, unique ignoring case, and no two spell one folder differently."""
    spelled: dict[str, tuple[str, bool]] = {}  # casefolded path -> (spelling, is a file)
    for name in names:
        segments = _check_path(name)
        for depth in range(1, len(segments) + 1):
            path = "/".join(segments[:depth])
            is_file = depth == len(segments)
            previous = spelled.get(path.casefold())
            if previous is None:
                spelled[path.casefold()] = (path, is_file)
            elif is_file or previous != (path, is_file):  # a folder may repeat, spelled the same
                raise BackupError(f"duplicate name in the backup: {_short(name)}")


def _open_zip(handle) -> zipfile.ZipFile:
    # zipfile reads the whole central directory into memory: bound it first, with its own parser.
    end = zipfile._EndRecData(handle)
    if end is None:
        raise BackupError("not a ZIP file")
    if end[zipfile._ECD_SIZE] > MAX_DIRECTORY_BYTES:
        raise BackupError(f"more than {MAX_ENTRIES} entries in the ZIP", 413)
    handle.seek(0)
    return zipfile.ZipFile(handle)


def _check_entry(info: zipfile.ZipInfo) -> str:
    name = info.orig_filename
    _check_path(name)
    if info.filename != name:
        raise BackupError(f"unsafe path in the backup: {_short(name)}")
    mode = info.external_attr >> 16
    if stat.S_IFMT(mode) not in (0, stat.S_IFREG) or info.external_attr & 0x400:
        raise BackupError(f"links and special files are not allowed: {_short(name)}")
    if info.flag_bits & 0x41:
        raise BackupError(f"encrypted entries are not allowed: {_short(name)}")
    if info.compress_type not in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED):
        raise BackupError(f"unsupported compression: {_short(name)}")
    return name


def _pump(archive, info, total: int, sink=None) -> tuple[int, str]:
    """Read one entry counting real bytes; returns (size, sha256), writing to `sink` if given."""
    digest, size = hashlib.sha256(), 0
    with archive.open(info) as source:
        while chunk := source.read(CHUNK):
            size += len(chunk)
            if size > MAX_FILE_BYTES:
                raise BackupError(f"{_short(info.filename)} is larger than 200 MiB", 413)
            if total + size > MAX_TOTAL_BYTES:
                raise BackupError("the backup is larger than 1 GiB decompressed", 413)
            digest.update(chunk)
            if sink is not None:
                sink.write(chunk)
    return size, digest.hexdigest()


def _read_manifest(archive, info) -> dict:
    chunks, size = [], 0
    with archive.open(info) as source:
        while chunk := source.read(CHUNK):
            size += len(chunk)
            if size > MAX_MANIFEST_BYTES:
                raise BackupError("backup.json is too large", 413)
            chunks.append(chunk)
    try:
        manifest = json.loads(b"".join(chunks).decode("utf-8"))
    except (ValueError, RecursionError) as error:
        raise BackupError("backup.json is not valid JSON") from error
    if not isinstance(manifest, dict) or manifest.get("schema") != SCHEMA:
        raise BackupError(f"not a {SCHEMA} backup")
    files, folders = manifest.get("files"), manifest.get("folders")
    if (
        not isinstance(files, list)
        or not isinstance(folders, list)
        or not isinstance(manifest.get("exports"), bool)
        or not isinstance(manifest.get("created_at"), str)
        or not isinstance(manifest.get("light_cad"), str)
    ):
        raise BackupError("backup.json is incomplete")
    for item in files:
        if not (
            isinstance(item, dict)
            and isinstance(item.get("path"), str)
            and type(item.get("size")) is int
            and isinstance(item.get("sha256"), str)
            and _SHA.fullmatch(item["sha256"])
        ):
            raise BackupError("backup.json has an invalid file record")
    for item in folders:
        if not (
            isinstance(item, dict)
            and isinstance(item.get("name"), str)
            and item.get("kind") in KINDS
        ):
            raise BackupError("backup.json has an invalid folder record")
    return manifest


class _Backup:
    """A validated backup: the open archive and what it holds."""

    def __init__(self, archive: zipfile.ZipFile):
        self.archive = archive
        infos = archive.infolist()
        if len(infos) > MAX_ENTRIES:
            raise BackupError(f"more than {MAX_ENTRIES} entries in the ZIP", 413)
        names = [_check_entry(info) for info in infos]
        _check_tree(names)
        self.infos = dict(zip(names, infos, strict=True))
        if MANIFEST not in self.infos:
            raise BackupError("backup.json is missing: this is not a library backup")
        self.manifest = _read_manifest(archive, self.infos.pop(MANIFEST))
        self.records = {item["path"]: item for item in self.manifest["files"]}
        if len(self.records) != len(self.manifest["files"]):
            raise BackupError("backup.json lists a file twice")
        if set(self.records) != set(self.infos):
            odd = sorted(set(self.records) ^ set(self.infos))[0]
            raise BackupError(f"missing or extra file in the backup: {_short(odd)}", 422)
        self._classify()
        self._verify()

    def _classify(self) -> None:
        self.projects: dict[str, dict[str, str]] = {}  # folder -> {relative path: zip name}
        self.versions: dict[str, dict[str, str]] = {}  # storage name -> the same
        self.tests: dict[str, str] = {}  # file name -> zip name
        self.stock: str | None = None
        for name in sorted(self.infos):
            parts = name.split("/")
            if name == "stock.json":
                self.stock = name
            elif parts[0] == "projects" and len(parts) >= 3:
                if parts[1].casefold() == TEMPLATE_FOLDER:
                    raise BackupError("a backup never holds projects/_template")
                self.projects.setdefault(parts[1], {})["/".join(parts[2:])] = name
            elif parts[0] == "versions" and len(parts) >= 3:
                self.versions.setdefault(parts[1], {})["/".join(parts[2:])] = name
            elif parts[0] == "tests" and len(parts) == 2 and _TEST_NAME.fullmatch(parts[1]):
                self.tests[parts[1]] = name
            else:
                raise BackupError(f"unexpected entry in the backup: {_short(name)}")
        folders = [item["name"] for item in self.manifest["folders"]]
        if sorted(folders) != sorted(self.projects):
            raise BackupError("backup.json does not match the folders in the ZIP", 422)
        self.kinds = {item["name"]: item["kind"] for item in self.manifest["folders"]}
        # Which folders each history and test belong to; one with no owner is not ours to write.
        self.version_owners = {
            storage: storage if storage in self.projects else storage.split("__")[0]
            for storage in self.versions
        }
        owners: dict[str, set[str]] = {}
        for folder, files in self.projects.items():
            pieces = [folder]
            if self.kinds[folder] == "project":
                pieces += [f"{folder}/{rel.split('/')[0]}" for rel in files if "/" in rel]
            for piece in pieces:
                owners.setdefault(_test_name(piece), set()).add(folder)
        self.test_owners = owners
        for storage, owner in self.version_owners.items():
            if owner not in self.projects:
                raise BackupError(f"history without its part: {_short(storage)}")
        for test in self.tests:
            if test not in owners:
                raise BackupError(f"test without its part: {_short(test)}")

    def _verify(self) -> None:
        total = 0
        for name, info in self.infos.items():
            size, digest = _pump(self.archive, info, total)
            total += size
            record = self.records[name]
            if size != record["size"] or digest != record["sha256"]:
                raise BackupError(f"{_short(name)} does not match its size or hash", 422)


@contextlib.contextmanager
def _backup(source):
    """Open and validate `source` (path or seekable binary file); errors become BackupError."""
    handle = None
    try:
        handle = source if hasattr(source, "read") else Path(source).open("rb")
        with _open_zip(handle) as archive:
            yield _Backup(archive)
    except _ZIP_ERRORS as error:
        raise BackupError(f"the ZIP is damaged or not supported: {error}") from error
    except OSError as error:
        raise BackupError(f"file error: {error.strerror or error}", 500) from error
    finally:
        if handle is not None and handle is not source:
            handle.close()


# ---- plan ----


def _listing(folder: Path) -> dict[str, Path]:
    """Casefolded name -> path of what `folder` holds (empty when it does not exist)."""
    if not folder.is_dir():
        return {}
    return {entry.name.casefold(): entry for entry in folder.iterdir()}


def _same(backup: _Backup, files: dict[str, str], folder: Path, exports: bool | None) -> bool:
    """True when `folder` would be backed up as exactly `files`, ignoring the case of names."""
    if not _is_real_dir(folder):
        return False
    found = {"/".join(rel).casefold(): path for rel, path in _walk(folder, exports=exports)}
    if set(found) != {rel.casefold() for rel in files}:
        return False
    for rel, name in files.items():
        record = backup.records[name]
        path = found[rel.casefold()]
        if path.stat().st_size != record["size"] or _hash_file(path)[1] != record["sha256"]:
            return False
    return True


def _read_backup_stock(backup: _Backup, existing_count: int) -> tuple[list[dict], list[dict]]:
    """Validate stock.json inside the backup and return (items_to_add, skipped_records)."""
    if backup.stock is None:
        return [], []
    chunks, size = [], 0
    with backup.archive.open(backup.infos[backup.stock]) as source:
        while chunk := source.read(CHUNK):
            size += len(chunk)
            if size > MAX_STOCK_BYTES:
                raise BackupError("stock.json is too large", 413)
            chunks.append(chunk)
    try:
        raw = json.loads(b"".join(chunks).decode("utf-8"))
    except (ValueError, RecursionError) as error:
        raise BackupError("stock.json is not valid JSON") from error
    if (
        not isinstance(raw, dict)
        or raw.get("schema") != STOCK_SCHEMA
        or not isinstance(raw.get("items"), list)
    ):
        raise BackupError(f"stock.json does not match {STOCK_SCHEMA}")
    to_add: list[dict] = []
    skipped: list[dict] = []
    for index, entry in enumerate(raw["items"]):
        if existing_count + len(to_add) >= MAX_STOCK_ITEMS:
            skipped.append(
                {
                    "path": f"stock.json[{index}]",
                    "reason": f"stock limit of {MAX_STOCK_ITEMS} items reached",
                }
            )
            continue
        try:
            to_add.append(validate_restore_item(entry))
        except StockError as error:
            skipped.append({"path": f"stock.json[{index}]", "reason": str(error)})
    return to_add, skipped


def _plan(
    backup: _Backup,
    projects_dir: Path,
    versions_dir: Path,
    tests_dir: Path,
    stock_file: Path | None = None,
) -> dict:
    if not projects_dir.is_dir():
        raise BackupError("the projects folder does not exist", 500)
    existing = _listing(projects_dir)
    taken = set(existing) | {name.casefold() for name in backup.projects}
    folders = []
    for name, files in backup.projects.items():
        current = existing.get(name.casefold())
        if current is None:
            action, target = "restored", name
        elif _same(backup, files, current, backup.manifest["exports"]):
            action, target = "unchanged", current.name
        else:
            number = 1
            target = f"{name}-restored"
            while target.casefold() in taken:
                number += 1
                target = f"{name}-restored-{number}"
            taken.add(target.casefold())
            action = "renamed"
        folders.append(
            {"name": name, "kind": backup.kinds[name], "action": action, "target": target}
        )
    renamed = {item["name"] for item in folders if item["action"] == "renamed"}
    skipped, versions, tests = [], [], []
    histories = _listing(versions_dir)
    for storage, files in backup.versions.items():
        path = f"versions/{storage}"
        owner = backup.version_owners[storage]
        current = histories.get(storage.casefold())
        if owner in renamed:
            skipped.append({"path": path, "reason": f"{owner} is restored under another name"})
        elif current is None:
            versions.append(storage)
        elif not _same(backup, files, current, None):
            skipped.append({"path": path, "reason": "a different history already exists"})
    current_tests = _listing(tests_dir)
    for test, name in backup.tests.items():
        path = f"tests/{test}"
        moved = sorted(backup.test_owners[test] & renamed)
        current = current_tests.get(test.casefold())
        if moved:
            skipped.append({"path": path, "reason": f"{moved[0]} is restored under another name"})
        elif current is None:
            tests.append(test)
        elif not (current.is_file() and _hash_file(current)[1] == backup.records[name]["sha256"]):
            skipped.append({"path": path, "reason": "a different file already exists"})
    plan = {
        "created_at": backup.manifest["created_at"],
        "light_cad": backup.manifest["light_cad"],
        "exports": backup.manifest["exports"],
        "folders": folders,
        "versions": versions,
        "tests": tests,
        "skipped": skipped,
    }
    if backup.stock is not None:
        resolved_stock = (
            projects_dir.parent / "stock.json" if stock_file is None else Path(stock_file)
        )
        if _is_link(resolved_stock):
            raise BackupError("stock.json must not be a symlink")
        try:
            existing = _read_stock_store(resolved_stock)
        except StockError as error:
            raise BackupError(str(error), error.status) from error
        to_add, stock_skipped = _read_backup_stock(backup, len(existing))
        skipped.extend(stock_skipped)
        plan["stock"] = {
            "action": "appended" if existing else "restored",
            "count": len(to_add),
            "skipped": len(stock_skipped),
        }
    return plan


def inspect_backup(
    source,
    *,
    projects_dir: Path = PROJECTS_DIR,
    versions_dir: Path = VERSIONS_DIR,
    tests_dir: Path = TESTS_DIR,
    stock_file: Path | None = None,
) -> dict:
    """Validate the ZIP and return what `restore_library` would do; writes nothing."""
    projects_dir = Path(projects_dir)
    resolved_stock = projects_dir.parent / "stock.json" if stock_file is None else Path(stock_file)
    with _backup(source) as backup:
        return _plan(backup, projects_dir, Path(versions_dir), Path(tests_dir), resolved_stock)


# ---- restore ----


def _extract(backup: _Backup, name: str, target: Path) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("xb") as sink:
        size, digest = _pump(backup.archive, backup.infos[name], 0, sink)
    record = backup.records[name]
    if size != record["size"] or digest != record["sha256"]:
        raise BackupError("the ZIP changed while it was being restored", 422)


def _retarget_variants(folder: Path, renames: dict[str, str]) -> None:
    """Point the variants inside a staged `folder` to the new name of a renamed template."""
    for path in folder.rglob(VARIANT_FILE):
        if path.stat().st_size > MAX_VARIANT_BYTES:
            continue
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (ValueError, RecursionError):
            continue
        template = data.get("template") if isinstance(data, dict) else None
        if isinstance(template, str) and template.casefold() in renames:
            data["template"] = renames[template.casefold()]
            text = json.dumps(data, ensure_ascii=False, indent=2) + "\n"
            path.write_text(text, encoding="utf-8", newline="\n")


def _make_dirs(folder: Path, created: list[Path]) -> None:
    """mkdir -p that remembers what it made, so a failure can take it back."""
    missing = []
    while not folder.exists():
        missing.append(folder)
        folder = folder.parent
    for path in reversed(missing):
        path.mkdir()
        created.append(path)


def _rename_new(source: Path, target: Path) -> None:
    if target.exists() or target.is_symlink():
        raise BackupError(f"{_short(target.name)} appeared while restoring; try again", 409)
    os.rename(source, target)


def _apply(
    backup: _Backup,
    plan: dict,
    projects_dir: Path,
    versions_dir: Path,
    tests_dir: Path,
    stock_file: Path | None = None,
) -> None:
    token = f".restore-{secrets.token_hex(6)}"
    staging = projects_dir / token
    history_staging = versions_dir / token
    made_dirs: list[Path] = []
    made_folders: list[Path] = []
    made_files: list[Path] = []
    stock_prev: tuple[Path, bytes | None] | None = None
    done = False
    try:
        staging.mkdir()
        moves = [item for item in plan["folders"] if item["action"] != "unchanged"]
        renames = {
            item["name"].casefold(): item["target"]
            for item in moves
            if item["action"] == "renamed"
        }
        for item in moves:
            folder = staging / "projects" / item["target"]
            for rel, name in backup.projects[item["name"]].items():
                _extract(backup, name, folder / rel)
            if renames:
                _retarget_variants(folder, renames)
        for test in plan["tests"]:
            _extract(backup, backup.tests[test], staging / "tests" / test)
        if plan["versions"]:
            _make_dirs(versions_dir, made_dirs)
            history_staging.mkdir()
            for storage in plan["versions"]:
                for rel, name in backup.versions[storage].items():
                    _extract(backup, name, history_staging / storage / rel)
        # Everything is extracted and verified: from here on there are only renames and copies.
        for item in moves:
            target = projects_dir / item["target"]
            _rename_new(staging / "projects" / item["target"], target)
            made_folders.append(target)
        for storage in plan["versions"]:
            target = versions_dir / storage
            _rename_new(history_staging / storage, target)
            made_folders.append(target)
        if plan["tests"]:
            _make_dirs(tests_dir, made_dirs)
        for test in plan["tests"]:
            target = tests_dir / test
            with (staging / "tests" / test).open("rb") as source, target.open("xb") as sink:
                made_files.append(target)
                shutil.copyfileobj(source, sink, CHUNK)
        if backup.stock is not None:
            resolved_stock = (
                projects_dir.parent / "stock.json" if stock_file is None else Path(stock_file)
            )
            if _is_link(resolved_stock):
                raise BackupError("stock.json must not be a symlink")
            existing = _read_stock_store(resolved_stock)
            to_add, _ = _read_backup_stock(backup, len(existing))
            if to_add:
                prev_bytes = resolved_stock.read_bytes() if resolved_stock.is_file() else None
                stock_prev = (resolved_stock, prev_bytes)
                _write_stock_store(resolved_stock, [*existing, *to_add])
        done = True
    except StockError as error:
        raise BackupError(str(error), error.status) from error
    finally:
        if not done:  # only what this call created
            if stock_prev is not None:
                stock_path, prev_bytes = stock_prev
                with contextlib.suppress(OSError):
                    if prev_bytes is None:
                        stock_path.unlink(missing_ok=True)
                    else:
                        stock_path.write_bytes(prev_bytes)
            for path in made_files:
                path.unlink(missing_ok=True)
            for path in made_folders:
                shutil.rmtree(path, ignore_errors=True)
        shutil.rmtree(staging, ignore_errors=True)
        shutil.rmtree(history_staging, ignore_errors=True)
        if not done:
            for path in reversed(made_dirs):
                with contextlib.suppress(OSError):
                    path.rmdir()


def restore_library(
    source,
    *,
    projects_dir: Path = PROJECTS_DIR,
    versions_dir: Path = VERSIONS_DIR,
    tests_dir: Path = TESTS_DIR,
    stock_file: Path | None = None,
) -> dict:
    """Validate the whole ZIP, then restore it; returns the plan that was carried out."""
    projects_dir, versions_dir, tests_dir = Path(projects_dir), Path(versions_dir), Path(tests_dir)
    resolved_stock = projects_dir.parent / "stock.json" if stock_file is None else Path(stock_file)
    with _backup(source) as backup:
        plan = _plan(backup, projects_dir, versions_dir, tests_dir, resolved_stock)
        _apply(backup, plan, projects_dir, versions_dir, tests_dir, resolved_stock)
    return plan
