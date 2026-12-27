"""Sirve el catálogo web en artifacts/web/ solo por localhost.

Arranca el build si hace falta (o con --rebuild) y levanta el http.server de la
stdlib en 127.0.0.1:3940. Todo lo que se sirve es fichero estático generado por
scripts/build_catalog.py, con dos cortapisas:

- solo acepta conexiones de localhost (es una herramienta local, igual que el visor
  de scripts/viewer_server.py);
- rechaza las peticiones cuya cabecera `Host` no sea la de su propia dirección,
  para que una web externa no pueda reclamar el sitio con un ataque DNS rebinding.

Las rutas propias son `POST /api/regenerate`, que reconstruye una pieza con otros
parámetros de diseño para el visor (decisión 2026-11-04), y `POST /api/open-in-studio`, que
pone la pieza en la cama de la A1 como 3MF (`scripts/plate.py`) y la abre en el Bambu Studio
de esta máquina (decisión 2026-12-02); `POST /api/slice` lamina la pieza con `scripts/slice.py`
y devuelve lo que informa Bambu Studio (solo con los valores del script, sin parámetros).
Las tres ejecutan programas aquí, así que:

- exige `Host` y `Origin` propios (127.0.0.1 o localhost con el puerto del servidor),
  rechaza `Sec-Fetch-Site` distinto de `same-origin` y pide `Content-Type:
  application/json`, que desde otra web obliga a un preflight CORS que este servidor no
  contesta: una web abierta en el navegador no puede lanzarla;
- solo acepta piezas y parámetros descubiertos en projects/
  (`light_cad.parts.validate_request`), con valores numéricos dentro de sus límites; nada de
  la petición llega a ningún código ni ruta salvo como número;
- cada una corre en un subproceso (`scripts/regenerate.py`, `scripts/plate.py --request`) con
  tiempo límite, de una en una, y escribe solo bajo `<sitio>/regen/` (artifacts/web/regen/) o
  artifacts/plates/catalog/, nunca en exports/ ni en un script de pieza; el ejecutable que se
  abre es el de `light_cad.bambu.find_studio`, nunca uno que diga la petición.

`POST /api/new-piece` (decisión 2026-12-02) escribe el borrador de una pieza nueva desde el
formulario «Nueva pieza»: `projects/<slug>/README.md`, las imágenes y los modelos 3D de
`modelos/` (2026-12-04), nada más (sin script), con `light_cad/newpiece.py`. No ejecuta nada, pero
escribe en projects/, así que pasa por las mismas comprobaciones de `Host`, `Origin`,
`Sec-Fetch-Site` y `Content-Type`; solo cambia el tope del cuerpo (MAX_NEW_BODY, con las imágenes
y los modelos en base64, frente a los 4096 bytes de las otras rutas), y se comprueba con
`Content-Length` antes de leer. El esquema es estricto, el slug no puede ser una ruta, el nombre de
cada fichero lo genera el servidor, y nunca sobrescribe una carpeta existente.

`POST /api/feather/stl` (decisión 2026-12-19) devuelve el STL de la pieza con los
parámetros editados para el panel opcional «Resistencia» (FEAther externo, embebido sin
modificar; con `block` opcional, un solo bloque); solo se ejecuta si el usuario pide la
descarga, con las mismas comprobaciones
y el mismo cerrojo, en un subproceso (`scripts/feather_export.py`).

`POST /api/trash`, `GET /api/trash`, `POST /api/trash/restore` y `POST /api/trash/empty`
(decisión 2026-12-17) mueven `projects/<pieza>/` a `artifacts/trash/` y de vuelta, con
`light_cad/trash.py`: nunca borran. Solo `empty` borra de verdad, y solo carpetas de la papelera
(nombre `<pieza>-<fecha>`, sin enlaces); pide `{"confirm": "empty"}`. El nombre de la pieza o de la
entrada pasa por una expresión regular estricta (sin separadores ni puntos), `_template` y las
carpetas ocultas se rechazan y restaurar nunca sobrescribe una carpeta. Pasan por las mismas
comprobaciones de `Host`, `Origin`, `Sec-Fetch-Site` y `Content-Type` y por el mismo cerrojo.

`POST /api/library/export`, `POST /api/library/inspect` y `POST /api/library/restore` (ficha T14)
hacen la copia de seguridad de toda la biblioteca y la restauran, con
`light_cad/library_backup.py`. Exportar recibe `{"exports": bool}` y responde el ZIP como
descarga; las otras dos reciben el ZIP como cuerpo (`Content-Type: application/zip`, que desde
otra web también obliga a un preflight) de hasta MAX_BACKUP_BODY bytes, comprobados con
`Content-Length` antes de leer, y lo guardan en un fichero temporal que siempre se borra. El ZIP
se valida entero antes de escribir, restaurar nunca sobrescribe ni borra un fichero y no ejecuta
ni reconstruye nada. Pasan por las mismas comprobaciones de `Host`, `Origin` y `Sec-Fetch-Site` y
por el mismo cerrojo.

Si el sitio es más viejo que las piezas o los docs, lo avisa al arrancar; la
reconstrucción es --rebuild, para que sirviendo no se pague el build de build123d.

Uso:
    python scripts/serve_catalog.py [--rebuild] [--host 127.0.0.1] [--port 3940]
"""

import argparse
import base64
import errno
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

# Permite importar light_cad/ al ejecutar el script directamente.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from light_cad.bambu import SLICE_TIMEOUT
from light_cad.library_backup import (
    BackupError,
    export_library,
    inspect_backup,
    restore_library,
)
from light_cad.newpiece import MAX_BODY as NEW_PIECE_MAX_BODY
from light_cad.newpiece import NewPieceError, create_draft
from light_cad.parts import ROOT, RequestError, piece_ids, validate_request
from light_cad.projects import (
    ProjectError,
    create_project,
    create_variant,
    delete_project,
    delete_variant,
    duplicate_variant,
    list_projects,
    read_variant,
    update_project,
    update_variant,
)
from light_cad.stock import (
    STOCK_FILE,
    StockError,
    list_stock,
)
from light_cad.stock import (
    delete_item as delete_stock_item,
)
from light_cad.stock import (
    save_items as save_stock_items,
)
from light_cad.trash import (
    TRASH_DIR,
    TrashError,
    empty_trash,
    list_trash,
    restore_piece,
    trash_piece,
)
from light_cad.versions import (
    MAX_NOTE_LEN,
    VERSION_ID_RE,
    VERSIONS_DIR,
    current_model_hash,
    diff_versions,
    get_version,
    list_versions,
    record_snapshot,
    restore_version,
    update_version,
)

# Solo IPv4 de loopback: el servidor no escucha en IPv6, y aceptar "::1" aquí
# daría un error de bind poco claro en vez de uno entendible.
LOOPBACK = ("127.0.0.1", "localhost")
DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 3940
SITE = ROOT / "artifacts" / "web"

API_PATH = "/api/regenerate"
STUDIO_PATH = "/api/open-in-studio"
SLICE_PATH = "/api/slice"
PLATE_PRESET_PATH = "/api/plate-preset"
NEW_PIECE_PATH = "/api/new-piece"
VERSIONS_PATH = "/api/versions"
VERSIONS_SAVE_PATH = "/api/versions/save"
VERSIONS_UPDATE_PATH = "/api/versions/update"
VERSIONS_PREVIEW_PATH = "/api/versions/preview"
VERSIONS_DIFF_PATH = "/api/versions/diff"
VERSIONS_RESTORE_PATH = "/api/versions/restore"
VALIDATION_PATH = "/api/validation"
VALIDATION_VALIDATE_PATH = "/api/validation/validate"
FEATHER_STL_PATH = "/api/feather/stl"
TRASH_PATH = "/api/trash"
TRASH_RESTORE_PATH = "/api/trash/restore"
TRASH_EMPTY_PATH = "/api/trash/empty"
LIBRARY_EXPORT_PATH = "/api/library/export"
LIBRARY_INSPECT_PATH = "/api/library/inspect"
LIBRARY_RESTORE_PATH = "/api/library/restore"
PROJECTS_PATH = "/api/projects"
PROJECTS_UPDATE_PATH = "/api/projects/update"
PROJECTS_DELETE_PATH = "/api/projects/delete"
VARIANTS_CREATE_PATH = "/api/variants/create"
VARIANTS_UPDATE_PATH = "/api/variants/update"
VARIANTS_DUPLICATE_PATH = "/api/variants/duplicate"
VARIANTS_DELETE_PATH = "/api/variants/delete"
STOCK_PATH = "/api/stock"
STOCK_SAVE_PATH = "/api/stock/save"
STOCK_DELETE_PATH = "/api/stock/delete"
PRESET_PLATES = {
    "calibration": ("calibration-holes", "calibration-clearance", "calibration-walls"),
}
MAX_BODY = 4096  # bytes; a request is a piece name and a handful of numbers
MAX_STOCK_BODY = 64 * 1024  # bytes; one or up to 30 stock items
MAX_NEW_BODY = NEW_PIECE_MAX_BODY  # bytes; images and 3D models as base64 plus the form text
MAX_BACKUP_BODY = 512 * 2**20  # bytes; a library backup ZIP
PROJECTS = ROOT / "projects"
TESTS = ROOT / "tests"
REGEN_TIMEOUT = 120  # seconds for one rebuild
REGEN_KEEP = 40  # rebuilds kept under <site>/regen/ (the oldest are deleted)
WORKER = ROOT / "scripts" / "regenerate.py"
VERSION_PREVIEW_WORKER = ROOT / "scripts" / "version_preview.py"
VALIDATION_WORKER = ROOT / "scripts" / "validate.py"
FEATHER_WORKER = ROOT / "scripts" / "feather_export.py"
BUILD_CATALOG_WORKER = ROOT / "scripts" / "build_catalog.py"
# Environment variables the worker gets: what Python needs to start, and nothing else (no
# secrets or tokens that happen to be set in this shell).
WORKER_ENV = ("SYSTEMROOT", "PATH", "TEMP", "TMP", "HOME", "USERPROFILE", "LOCALAPPDATA")
# The plate worker also has to find and start Bambu Studio (light_cad/bambu.py).
STUDIO_ENV = WORKER_ENV + ("BAMBU_STUDIO", "PROGRAMFILES", "PROGRAMFILES(X86)", "APPDATA")
PLATE_WORKER = ROOT / "scripts" / "plate.py"
PLATES = ROOT / "artifacts" / "plates" / "catalog"
SLICE_WORKER = ROOT / "scripts" / "slice.py"
SLICES = ROOT / "artifacts" / "slices"
SLICE_MARGIN = 60  # s, on top of light_cad.bambu.SLICE_TIMEOUT, for the build and the profiles
SLICE_LOG_LINES = 20  # lines of the worker's output returned with the reports

# Fuentes que build_catalog.py copia al sitio; si alguna es más nueva que el
# manifiesto generado, el sitio está obsoleto.
SOURCE_DIRS = ("web", "projects", "docs", "artifacts/anatomy")


def _build_catalog(out: Path) -> None:
    """Importa y ejecuta el builder. Import tardío: arrastra build123d y Pillow,
    y solo hacen falta cuando hay que construir."""
    from scripts.build_catalog import build_catalog

    build_catalog(out, versions_dir=VERSIONS_DIR)


def ensure_site(rebuild: bool = False) -> Path:
    """Site construido, generándolo si no existe (o si piden reconstruirlo)."""
    if rebuild or not (SITE / "manifest.json").is_file():
        _build_catalog(SITE)
    return SITE


def stale_sources(directory: Path, root: Path = ROOT) -> list[Path]:
    """Fuentes más nuevas que el manifiesto de `directory` (vacío si no hay sitio)."""
    manifest = directory / "manifest.json"
    if not manifest.is_file():
        return []
    built = manifest.stat().st_mtime
    stale = []
    for name in SOURCE_DIRS:
        source = root / name
        if not source.is_dir():
            continue
        for path in source.rglob("*"):
            parts = path.relative_to(source).parts
            if any(part == "__pycache__" or part.startswith(".") for part in parts):
                continue
            if path.is_file() and path.stat().st_mtime > built:
                stale.append(path)
    return sorted(stale)


def _source_stamp(piece: str) -> list:
    """Name, size and mtime of the piece's files, so edited sources do not reuse old results."""
    folders = [ROOT / "projects" / piece, ROOT / "light_cad"]
    variant = read_variant(piece, projects_dir=PROJECTS)
    if variant is not None:
        folders.append(ROOT / "projects" / variant["template"])
    stamp = []
    for folder in folders:
        if not folder.is_dir():
            continue
        for path in sorted(folder.iterdir()):
            if path.is_file() and (
                path.suffix in {".py", ".md"} or path.name in {"variant.json", "meta.json"}
            ):
                info = path.stat()
                stamp.append((path.parent.name, path.name, info.st_size, info.st_mtime_ns))
    return stamp


def run_regeneration(piece: str, params: dict, regen_dir: Path) -> dict:
    """Rebuild a validated request in a subprocess; returns result.json with site-relative paths.

    Raises RequestError with the status to answer with when the build fails or times out.
    """
    key = hashlib.sha256(
        json.dumps([piece, sorted(params.items()), _source_stamp(piece)]).encode()
    ).hexdigest()[:20]
    # `piece` is an element of piece_ids() and `key` is hex: neither comes from the request text.
    out = regen_dir / piece / key
    if not (out / "result.json").is_file():
        shutil.rmtree(out, ignore_errors=True)
        env = {name: os.environ[name] for name in WORKER_ENV if name in os.environ}
        try:
            done = subprocess.run(  # no shell; fixed argument list
                [sys.executable, "-I", str(WORKER), "--out", str(out)],
                input=json.dumps({"piece": piece, "params": params}),
                capture_output=True,
                text=True,
                encoding="utf-8",
                timeout=REGEN_TIMEOUT,
                cwd=ROOT,
                env=env,
            )
        except subprocess.TimeoutExpired as error:
            shutil.rmtree(out, ignore_errors=True)
            raise RequestError(
                f"the model took more than {REGEN_TIMEOUT} s to build", 504
            ) from error
        if done.returncode != 0 or not (out / "result.json").is_file():
            shutil.rmtree(out, ignore_errors=True)
            last = (done.stderr.strip().splitlines() or ["no output"])[-1][:200]
            raise RequestError(f"the model did not build with these values ({last})", 422)
        _prune(regen_dir)
    result = json.loads((out / "result.json").read_text(encoding="utf-8"))
    prefix = f"regen/{piece}/{key}/"
    for block in result["blocks"]:
        block["glb"] = prefix + block["glb"]
    result["stl"] = prefix + result["stl"]
    return result


def run_open_in_studio(piece: str, params: dict, plates_dir: Path = PLATES) -> dict:
    """Lay a validated request out on the plate in a subprocess and open it in Bambu Studio.

    Returns {"files": [3MF names]}. Raises RequestError when the worker fails or times out.
    """
    key = hashlib.sha256(
        json.dumps([piece, sorted(params.items()), _source_stamp(piece)]).encode()
    ).hexdigest()[:20]
    out = plates_dir / piece / key  # piece is from piece_ids(), key is hex
    env = {name: os.environ[name] for name in STUDIO_ENV if name in os.environ}
    try:
        done = subprocess.run(  # no shell; fixed argument list
            [sys.executable, "-I", str(PLATE_WORKER), "--request", "--open", "--out", str(out)],
            input=json.dumps({"piece": piece, "params": params}),
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=REGEN_TIMEOUT,
            cwd=ROOT,
            env=env,
        )
    except subprocess.TimeoutExpired as error:
        raise RequestError(f"the plate took more than {REGEN_TIMEOUT} s to build", 504) from error
    if done.returncode != 0:
        last = (done.stderr.strip().splitlines() or ["no output"])[-1][:200]
        raise RequestError(f"could not open it in Bambu Studio ({last})", 422)
    _prune(plates_dir)
    return {"files": sorted(path.name for path in out.glob("*.3mf"))}


def _tail(text: str, count: int = SLICE_LOG_LINES) -> list[str]:
    return [line for line in text.splitlines() if line.strip()][-count:]


def run_slice(piece: str, slices_dir: Path = SLICES) -> dict:
    """Slice a validated piece with scripts/slice.py in a subprocess and read its reports.

    Returns {"reports": [report.json contents], "log": [last lines of the output]}. Only the
    reports written during this run count: an older one of the same piece is not an answer.
    Raises RequestError (422) with the last meaningful line when the slice fails.
    """
    return _run_slice_pieces([piece], piece, slices_dir)


def _run_slice_pieces(pieces: list[str], name: str, slices_dir: Path = SLICES) -> dict:
    """Run scripts/slice.py for `pieces` under `name` and return its new report.json files."""
    started = time.time() - 2  # file mtimes can be coarser than the clock
    env = {name: os.environ[name] for name in STUDIO_ENV if name in os.environ}
    command = [sys.executable, "-I", str(SLICE_WORKER), *pieces]
    if len(pieces) > 1 or name != pieces[0]:
        command.extend(["--name", name])
    try:
        done = subprocess.run(  # no shell; fixed argument list, pieces are validated
            command,
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=SLICE_TIMEOUT + SLICE_MARGIN,
            cwd=ROOT,
            env=env,
        )
    except subprocess.TimeoutExpired as error:
        raise RequestError(f"slicing took more than {SLICE_TIMEOUT} s", 504) from error
    log = _tail(done.stdout or "")
    if done.returncode != 0:
        last = (_tail(done.stderr or "", 1) or log[-1:] or ["no output"])[-1][:300]
        raise RequestError(last, 422)
    plate = re.compile(rf"{re.escape(name)}(-plate\d+)?\.report\.json")
    paths = sorted(
        path
        for path in slices_dir.glob(f"{name}*.report.json")
        if plate.fullmatch(path.name) and path.stat().st_mtime >= started
    )
    try:
        reports = [json.loads(path.read_text(encoding="utf-8")) for path in paths]
    except ValueError as error:
        raise RequestError("the slice report is not valid JSON", 422) from error
    if not reports:
        raise RequestError("the slice finished but wrote no report", 422)
    return {"reports": reports, "log": log}


def run_plate_preset(
    preset: str,
    action: str,
    plates_dir: Path = ROOT / "artifacts" / "plates",
    slices_dir: Path = SLICES,
) -> dict:
    """Open or slice a fixed multi-piece preset plate (only PRESET_PLATES keys are accepted)."""
    pieces = PRESET_PLATES.get(preset)
    if pieces is None:
        raise RequestError(f"unknown plate preset: {preset}", 400)
    if action not in ("open", "slice"):
        raise RequestError("action must be 'open' or 'slice'", 400)
    if action == "slice":
        return _run_slice_pieces(list(pieces), preset, slices_dir)

    started = time.time() - 2
    env = {name: os.environ[name] for name in STUDIO_ENV if name in os.environ}
    try:
        done = subprocess.run(  # no shell; fixed argument list from PRESET_PLATES
            [
                sys.executable,
                "-I",
                str(PLATE_WORKER),
                *pieces,
                "--name",
                preset,
                "--open",
                "--out",
                str(plates_dir),
            ],
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=REGEN_TIMEOUT,
            cwd=ROOT,
            env=env,
        )
    except subprocess.TimeoutExpired as error:
        raise RequestError(f"the plate took more than {REGEN_TIMEOUT} s to build", 504) from error
    if done.returncode != 0:
        last = (done.stderr.strip().splitlines() or ["no output"])[-1][:200]
        raise RequestError(f"could not open it in Bambu Studio ({last})", 422)
    plate_re = re.compile(rf"{re.escape(preset)}(-plate\d+)?\.3mf")
    files = sorted(
        path.name
        for path in plates_dir.glob(f"{preset}*.3mf")
        if plate_re.fullmatch(path.name) and path.stat().st_mtime >= started
    )
    return {"files": files or [f"{preset}.3mf"]}


def run_new_piece(request: object, projects_dir: Path = PROJECTS) -> dict:
    """Write the draft of a new piece (light_cad/newpiece.py); returns where it was saved.

    Raises RequestError with the status to answer with when the request is refused.
    """
    try:
        return create_draft(request, projects_dir)
    except NewPieceError as error:
        raise RequestError(str(error), error.status) from error


def run_export_library(
    target: Path,
    exports: bool,
    projects_dir: Path = PROJECTS,
    versions_dir: Path = VERSIONS_DIR,
    tests_dir: Path = TESTS,
) -> dict:
    """Write the library backup ZIP to `target` (light_cad/library_backup.py)."""
    try:
        return export_library(
            target,
            exports=exports,
            projects_dir=projects_dir,
            versions_dir=versions_dir,
            tests_dir=tests_dir,
        )
    except BackupError as error:
        raise RequestError(str(error), error.status) from error


def run_inspect_backup(
    source: Path,
    projects_dir: Path = PROJECTS,
    versions_dir: Path = VERSIONS_DIR,
    tests_dir: Path = TESTS,
) -> dict:
    """What restoring the uploaded ZIP would do; writes nothing."""
    try:
        return inspect_backup(
            source, projects_dir=projects_dir, versions_dir=versions_dir, tests_dir=tests_dir
        )
    except BackupError as error:
        raise RequestError(str(error), error.status) from error


def run_restore_library(
    source: Path,
    projects_dir: Path = PROJECTS,
    versions_dir: Path = VERSIONS_DIR,
    tests_dir: Path = TESTS,
) -> dict:
    """Restore the uploaded ZIP; never overwrites, never builds anything."""
    try:
        return restore_library(
            source, projects_dir=projects_dir, versions_dir=versions_dir, tests_dir=tests_dir
        )
    except BackupError as error:
        raise RequestError(str(error), error.status) from error


def _validate_piece_id(piece: object) -> str:
    if not isinstance(piece, str) or not piece:
        raise RequestError("piece must be a string", 400)
    matches = [known for known in piece_ids() if known == piece]
    if not matches:
        raise RequestError("unknown piece", 404)
    return matches[0]


def _validate_version_id(version_id: object) -> str:
    if not isinstance(version_id, str) or not VERSION_ID_RE.fullmatch(version_id):
        raise RequestError("invalid version_id", 400)
    return version_id


def run_list_versions(
    piece: str,
    versions_dir: Path = VERSIONS_DIR,
    projects_dir: Path = PROJECTS,
) -> dict:
    """List stored snapshots and current working hash for `piece`."""
    piece = _validate_piece_id(piece)
    return {
        "piece": piece,
        "current_hash": current_model_hash(piece, projects_dir=projects_dir),
        "versions": list_versions(
            piece, versions_dir=versions_dir, projects_dir=projects_dir
        ),
    }


def run_save_version(
    piece: str,
    note: str = "",
    pinned: bool = False,
    versions_dir: Path = VERSIONS_DIR,
    projects_dir: Path = PROJECTS,
) -> dict:
    """Record a manual snapshot for `piece` and return the updated version list."""
    piece = _validate_piece_id(piece)
    try:
        meta = record_snapshot(
            piece,
            source="manual",
            note=note,
            pinned=pinned,
            projects_dir=projects_dir,
            versions_dir=versions_dir,
        )
    except FileNotFoundError as error:
        raise RequestError(str(error), 404) from error
    except ValueError as error:
        raise RequestError(str(error), 400) from error
    return {"version": meta, **run_list_versions(piece, versions_dir, projects_dir)}


def run_update_version(
    piece: str,
    version_id: str,
    note: str | None = None,
    pinned: bool | None = None,
    versions_dir: Path = VERSIONS_DIR,
    projects_dir: Path = PROJECTS,
) -> dict:
    """Update `note` and/or `pinned` on a snapshot and return the updated list."""
    piece = _validate_piece_id(piece)
    version_id = _validate_version_id(version_id)
    try:
        meta = update_version(
            piece,
            version_id,
            note=note,
            pinned=pinned,
            versions_dir=versions_dir,
        )
    except FileNotFoundError as error:
        raise RequestError(str(error), 404) from error
    except ValueError as error:
        raise RequestError(str(error), 400) from error
    return {"version": meta, **run_list_versions(piece, versions_dir, projects_dir)}


def run_diff_version(
    piece: str,
    version_id: str,
    against: str | None = None,
    versions_dir: Path = VERSIONS_DIR,
    projects_dir: Path = PROJECTS,
) -> dict:
    """Compare a snapshot against another snapshot or the current working copy."""
    piece = _validate_piece_id(piece)
    version_id = _validate_version_id(version_id)
    if against is not None:
        against = _validate_version_id(against)
    try:
        return diff_versions(
            piece,
            version_id,
            against,
            projects_dir=projects_dir,
            versions_dir=versions_dir,
        )
    except FileNotFoundError as error:
        raise RequestError(str(error), 404) from error
    except ValueError as error:
        raise RequestError(str(error), 400) from error


def run_preview_version(
    piece: str,
    version_id: str,
    cache_dir: Path,
    versions_dir: Path = VERSIONS_DIR,
) -> dict:
    """Build GLB/STL/STEP for a stored snapshot in a subprocess and return site-relative URLs."""
    piece = _validate_piece_id(piece)
    version_id = _validate_version_id(version_id)
    try:
        get_version(piece, version_id, versions_dir=versions_dir)
    except FileNotFoundError as error:
        raise RequestError(str(error), 404) from error
    except ValueError as error:
        raise RequestError(str(error), 400) from error

    out = cache_dir / piece / version_id
    if not (out / "result.json").is_file():
        shutil.rmtree(out, ignore_errors=True)
        env = {name: os.environ[name] for name in WORKER_ENV if name in os.environ}
        try:
            done = subprocess.run(  # no shell; fixed argument list
                [
                    sys.executable,
                    "-I",
                    str(VERSION_PREVIEW_WORKER),
                    "--out",
                    str(out),
                    "--versions-dir",
                    str(versions_dir),
                ],
                input=json.dumps({"piece": piece, "version_id": version_id}),
                capture_output=True,
                text=True,
                encoding="utf-8",
                timeout=REGEN_TIMEOUT,
                cwd=ROOT,
                env=env,
            )
        except subprocess.TimeoutExpired as error:
            shutil.rmtree(out, ignore_errors=True)
            raise RequestError(
                f"the version took more than {REGEN_TIMEOUT} s to build", 504
            ) from error
        if done.returncode != 0 or not (out / "result.json").is_file():
            shutil.rmtree(out, ignore_errors=True)
            last = (done.stderr.strip().splitlines() or ["no output"])[-1][:200]
            raise RequestError(f"could not build this version ({last})", 422)
        _prune(cache_dir)

    result = json.loads((out / "result.json").read_text(encoding="utf-8"))
    prefix = f"versions/{piece}/{version_id}/"
    for block in result["blocks"]:
        block["glb"] = prefix + block["glb"]
    for item in result.get("downloads", []):
        item["path"] = prefix + item["path"]
    return result


def run_restore_version(
    piece: str,
    version_id: str,
    include_readme: bool,
    site_dir: Path,
    versions_dir: Path = VERSIONS_DIR,
    projects_dir: Path = PROJECTS,
) -> dict:
    """Restore `version_id` with pre-restore backup and update the piece in `site_dir`."""
    piece = _validate_piece_id(piece)
    version_id = _validate_version_id(version_id)
    try:
        restored = restore_version(
            piece,
            version_id,
            include_readme=include_readme,
            backup=True,
            projects_dir=projects_dir,
            versions_dir=versions_dir,
        )
    except FileNotFoundError as error:
        raise RequestError(str(error), 404) from error
    except ValueError as error:
        raise RequestError(str(error), 400) from error

    env = {name: os.environ[name] for name in WORKER_ENV if name in os.environ}
    try:
        done = subprocess.run(  # no shell; fixed argument list
            [
                sys.executable,
                "-I",
                str(BUILD_CATALOG_WORKER),
                "--out",
                str(site_dir),
                "--update-piece",
                piece,
                "--no-snapshot",
            ],
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=REGEN_TIMEOUT,
            cwd=ROOT,
            env=env,
        )
    except subprocess.TimeoutExpired as error:
        raise RequestError(
            f"rebuilding {piece} took more than {REGEN_TIMEOUT} s", 504
        ) from error
    if done.returncode != 0:
        last = (done.stderr.strip().splitlines() or ["no output"])[-1][:200]
        raise RequestError(
            f"restored files, but catalog rebuild failed ({last})", 422
        )
    return {
        "restored": restored["restored"],
        "backup_id": restored["backup_id"],
        "files": restored["files"],
        **run_list_versions(piece, versions_dir, projects_dir),
    }


def run_validation(
    action: str,
    piece: str,
    params: dict,
    note: str = "",
    override: bool = False,
) -> dict:
    """Review report / accept a build in a subprocess (scripts/validate.py).

    The piece and params are already validated; the worker builds geometry, so
    it runs isolated like regeneration. A refused acceptance (blocking check
    failed, no override) answers 409 with the report attached.
    """
    piece = _validate_piece_id(piece)
    env = {name: os.environ[name] for name in WORKER_ENV if name in os.environ}
    try:
        done = subprocess.run(  # no shell; fixed argument list
            [sys.executable, "-I", str(VALIDATION_WORKER)],
            input=json.dumps(
                {
                    "action": action,
                    "piece": piece,
                    "params": params,
                    "note": note,
                    "override": override,
                }
            ),
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=REGEN_TIMEOUT,
            cwd=ROOT,
            env=env,
        )
    except subprocess.TimeoutExpired as error:
        raise RequestError(
            f"validation took more than {REGEN_TIMEOUT} s", 504
        ) from error
    try:
        result = json.loads(done.stdout)
    except ValueError:
        last = (done.stderr.strip().splitlines() or ["no output"])[-1][:200]
        raise RequestError(f"validation failed ({last})", 422) from None
    if done.returncode == 3:  # ValidationRefused: report travels with the error
        error = RequestError(result.get("error", "validation refused"), 409)
        error.report = result.get("report")
        raise error
    if done.returncode != 0:
        raise RequestError(result.get("error", "validation failed"), 422)
    return result


def run_feather_stl(
    piece: str, params: dict, block: str | None = None
) -> tuple[str, str, bytes]:
    """STL for the optional FEAther hand-off, built in a subprocess.

    Returns (filename, fingerprint, stl_bytes). Only runs when the user asks
    for the download from the «Resistencia» panel; nothing here is part of
    validation. The piece and params are already validated; `block` is only
    checked to be a string, and the worker refuses a name the piece lacks.
    """
    piece = _validate_piece_id(piece)
    env = {name: os.environ[name] for name in WORKER_ENV if name in os.environ}
    try:
        done = subprocess.run(  # no shell; fixed argument list
            [sys.executable, "-I", str(FEATHER_WORKER)],
            input=json.dumps({"piece": piece, "params": params, "block": block}),
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=REGEN_TIMEOUT,
            cwd=ROOT,
            env=env,
        )
    except subprocess.TimeoutExpired as error:
        raise RequestError(
            f"the STL export took more than {REGEN_TIMEOUT} s", 504
        ) from error
    try:
        result = json.loads(done.stdout)
    except ValueError:
        last = (done.stderr.strip().splitlines() or ["no output"])[-1][:200]
        raise RequestError(f"the STL export failed ({last})", 422) from None
    if done.returncode != 0:
        raise RequestError(result.get("error", "the STL export failed"), 422)
    return result["filename"], result["fingerprint"], base64.b64decode(result["stl_base64"])


def _write_manifest(site_dir: Path, mutate) -> None:
    """Apply `mutate(manifest)` to `<site>/manifest.json`, replacing it atomically if it exists."""
    manifest_path = site_dir / "manifest.json"
    if not manifest_path.is_file():
        return
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    mutate(manifest)
    tmp_path = manifest_path.with_name("manifest.json.tmp")
    tmp_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp_path, manifest_path)


def run_trash_piece(
    piece: object,
    site_dir: Path,
    projects_dir: Path = PROJECTS,
    trash_dir: Path = TRASH_DIR,
) -> dict:
    """Move `piece` to the trash and take it out of the catalog's manifest."""
    try:
        entry = trash_piece(piece, projects_dir, trash_dir)
    except TrashError as error:
        raise RequestError(str(error), error.status) from error

    def drop(manifest: dict) -> None:
        gone = entry["piece"]
        manifest["pieces"] = [p for p in manifest.get("pieces", []) if p.get("id") != gone]
        manifest["illustrations"] = [
            i for i in manifest.get("illustrations", []) if i.get("piece") != gone
        ]

    _write_manifest(site_dir, drop)
    return {"trashed": entry, "trash": list_trash(trash_dir)}


def run_list_trash(trash_dir: Path = TRASH_DIR) -> dict:
    return {"trash": list_trash(trash_dir)}


def run_restore_trash(
    entry_id: object,
    site_dir: Path,
    projects_dir: Path = PROJECTS,
    trash_dir: Path = TRASH_DIR,
) -> dict:
    """Put a trashed piece back and, when it has a script, rebuild its catalog entry."""
    try:
        restored = restore_piece(entry_id, projects_dir, trash_dir)
    except TrashError as error:
        raise RequestError(str(error), error.status) from error
    piece = restored["piece"]
    rebuilt = None
    if piece in piece_ids(projects_dir=projects_dir):  # a draft has no script: not in the catalog
        env = {name: os.environ[name] for name in WORKER_ENV if name in os.environ}
        try:
            done = subprocess.run(  # no shell; fixed argument list
                [
                    sys.executable, "-I", str(BUILD_CATALOG_WORKER),
                    "--out", str(site_dir), "--update-piece", piece, "--no-snapshot",
                ],
                capture_output=True,
                text=True,
                encoding="utf-8",
                timeout=REGEN_TIMEOUT,
                cwd=ROOT,
                env=env,
            )
            rebuilt = done.returncode == 0
        except subprocess.TimeoutExpired:
            rebuilt = False
    return {
        "restored": piece,
        "catalog_rebuilt": rebuilt,  # None: a draft, not in the catalog; False: rebuild failed
        "trash": list_trash(trash_dir),
    }


def run_empty_trash(trash_dir: Path = TRASH_DIR) -> dict:
    return {**empty_trash(trash_dir), "trash": list_trash(trash_dir)}


def _rebuild_catalog_piece(piece: str, site_dir: Path) -> bool:
    env = {name: os.environ[name] for name in WORKER_ENV if name in os.environ}
    try:
        done = subprocess.run(  # no shell; fixed argument list
            [
                sys.executable,
                "-I",
                str(BUILD_CATALOG_WORKER),
                "--out",
                str(site_dir),
                "--update-piece",
                piece,
                "--no-snapshot",
            ],
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=REGEN_TIMEOUT,
            cwd=ROOT,
            env=env,
        )
    except subprocess.TimeoutExpired as error:
        raise RequestError(f"rebuilding {piece} took more than {REGEN_TIMEOUT} s", 504) from error
    if done.returncode != 0:
        last = (done.stderr.strip().splitlines() or ["no output"])[-1][:200]
        raise RequestError(f"catalog rebuild failed for {piece} ({last})", 422)
    return True


def run_list_projects(projects_dir: Path = PROJECTS) -> dict:
    return {"projects": list_projects(projects_dir=projects_dir)}


def run_create_project(
    request: dict, site_dir: Path, projects_dir: Path = PROJECTS
) -> dict:
    try:
        project = create_project(
            name=request.get("name", ""),
            description=request.get("description", ""),
            slug=request.get("slug"),
            projects_dir=projects_dir,
        )
    except ProjectError as error:
        raise RequestError(str(error), error.status) from error
    _write_manifest(
        site_dir, lambda m: m.__setitem__("projects", list_projects(projects_dir=projects_dir))
    )
    return {"project": project, "projects": list_projects(projects_dir=projects_dir)}


def run_update_project(
    request: dict, site_dir: Path, projects_dir: Path = PROJECTS
) -> dict:
    try:
        project = update_project(
            request.get("id", ""),
            name=request.get("name"),
            description=request.get("description"),
            projects_dir=projects_dir,
        )
    except ProjectError as error:
        raise RequestError(str(error), error.status) from error
    _write_manifest(
        site_dir, lambda m: m.__setitem__("projects", list_projects(projects_dir=projects_dir))
    )
    return {"project": project, "projects": list_projects(projects_dir=projects_dir)}


def run_delete_project(
    request: dict, site_dir: Path, projects_dir: Path = PROJECTS
) -> dict:
    try:
        delete_project(request.get("id", ""), projects_dir=projects_dir)
    except ProjectError as error:
        raise RequestError(str(error), error.status) from error
    _write_manifest(
        site_dir, lambda m: m.__setitem__("projects", list_projects(projects_dir=projects_dir))
    )
    return {"deleted": request.get("id"), "projects": list_projects(projects_dir=projects_dir)}


def run_create_variant(
    request: dict,
    site_dir: Path,
    projects_dir: Path = PROJECTS,
    rebuild_site: bool = True,
) -> dict:
    try:
        variant = create_variant(
            project=request.get("project", ""),
            name=request.get("name", ""),
            template=request.get("template", ""),
            parameters=request.get("parameters"),
            locked=request.get("locked", False),
            notes=request.get("notes", ""),
            slug=request.get("slug"),
            projects_dir=projects_dir,
        )
    except ProjectError as error:
        raise RequestError(str(error), error.status) from error
    if rebuild_site:
        _rebuild_catalog_piece(variant["id"], site_dir)
    else:
        _write_manifest(
            site_dir, lambda m: m.__setitem__("projects", list_projects(projects_dir=projects_dir))
        )
    return {"variant": variant, "projects": list_projects(projects_dir=projects_dir)}


def run_update_variant(
    request: dict,
    site_dir: Path,
    projects_dir: Path = PROJECTS,
    rebuild_site: bool = True,
) -> dict:
    params_changed = "parameters" in request and request.get("parameters") is not None
    try:
        updated = update_variant(
            request.get("piece", ""),
            name=request.get("name"),
            parameters=request.get("parameters"),
            locked=request.get("locked"),
            notes=request.get("notes"),
            projects_dir=projects_dir,
        )
    except ProjectError as error:
        raise RequestError(str(error), error.status) from error
    piece_id = updated["id"]
    if params_changed and rebuild_site:
        _rebuild_catalog_piece(piece_id, site_dir)
    else:
        def patch_meta(manifest: dict) -> None:
            for item in manifest.get("pieces", []):
                if item.get("id") == piece_id:
                    if updated.get("name"):
                        item["title"] = updated["name"]
                    item["locked"] = bool(updated.get("locked", False))
                    item["notes"] = updated.get("notes", "")
                    if "parameters" in updated:
                        item["saved_params"] = dict(updated["parameters"])
            manifest["projects"] = list_projects(projects_dir=projects_dir)

        _write_manifest(site_dir, patch_meta)
    return {"variant": updated, "projects": list_projects(projects_dir=projects_dir)}


def run_duplicate_variant(
    request: dict,
    site_dir: Path,
    projects_dir: Path = PROJECTS,
    rebuild_site: bool = True,
) -> dict:
    try:
        variant = duplicate_variant(
            request.get("piece", ""),
            target_project=request.get("project"),
            name=request.get("name"),
            notes=request.get("notes"),
            slug=request.get("slug"),
            projects_dir=projects_dir,
        )
    except ProjectError as error:
        raise RequestError(str(error), error.status) from error
    if rebuild_site:
        _rebuild_catalog_piece(variant["id"], site_dir)
    else:
        _write_manifest(
            site_dir, lambda m: m.__setitem__("projects", list_projects(projects_dir=projects_dir))
        )
    return {"variant": variant, "projects": list_projects(projects_dir=projects_dir)}


def run_delete_variant(
    request: dict, site_dir: Path, projects_dir: Path = PROJECTS
) -> dict:
    piece_id = request.get("piece", "")
    try:
        delete_variant(piece_id, projects_dir=projects_dir)
    except ProjectError as error:
        raise RequestError(str(error), error.status) from error

    def drop(manifest: dict) -> None:
        manifest["pieces"] = [p for p in manifest.get("pieces", []) if p.get("id") != piece_id]
        manifest["projects"] = list_projects(projects_dir=projects_dir)

    _write_manifest(site_dir, drop)
    return {"deleted": piece_id, "projects": list_projects(projects_dir=projects_dir)}


def run_list_stock(query: dict | None = None, stock_file: Path = STOCK_FILE) -> dict:
    query = query or {}
    def first(name: str) -> str | None:
        values = query.get(name)
        return values[0] if values and values[0] != "" else None

    def flag(name: str, default: bool) -> bool:
        raw = first(name)
        if raw is None:
            return default
        return raw.casefold() in ("1", "true", "yes")

    try:
        return list_stock(
            stock_file=stock_file,
            kind=first("kind"),
            category=first("category"),
            material=first("material"),
            query=first("query"),
            include_out=flag("include_out", True),
            include_retired=flag("include_retired", True),
        )
    except StockError as error:
        raise RequestError(str(error), error.status) from error


def run_save_stock(request: dict, stock_file: Path = STOCK_FILE) -> dict:
    if not isinstance(request, dict):
        raise RequestError("body must be a JSON object", 400)
    if "items" in request:
        if set(request) != {"items"}:
            raise RequestError("send {'items': [...]} or a single stock item object", 400)
        items = request["items"]
    else:
        items = [request]
    try:
        saved = save_stock_items(items, stock_file=stock_file)
        listing = list_stock(stock_file=stock_file, include_out=True, include_retired=True)
    except StockError as error:
        raise RequestError(str(error), error.status) from error
    return {"saved": saved, **listing}


def run_delete_stock(request: dict, stock_file: Path = STOCK_FILE) -> dict:
    if not isinstance(request, dict) or set(request) != {"id"}:
        raise RequestError("send {'id': '...'}", 400)
    try:
        deleted = delete_stock_item(request["id"], stock_file=stock_file)
        listing = list_stock(stock_file=stock_file, include_out=True, include_retired=True)
    except StockError as error:
        raise RequestError(str(error), error.status) from error
    return {**deleted, **listing}


def _prune(regen_dir: Path) -> None:
    """Keep the newest REGEN_KEEP rebuilds (supporting both 1- and 2-segment piece IDs)."""
    if not regen_dir.is_dir():
        return
    folders = [
        marker.parent
        for marker in regen_dir.rglob("result.json")
        if marker.is_file() and not marker.is_symlink()
    ]
    folders.sort(key=lambda path: path.stat().st_mtime, reverse=True)
    for old in folders[REGEN_KEEP:]:
        shutil.rmtree(old, ignore_errors=True)


_REFUSED = object()  # CatalogHandler._read_json already answered


class CatalogHandler(SimpleHTTPRequestHandler):
    """Handler estático que solo responde a su propia cabecera `Host`.

    El `Host` es lo único que distingue una web maliciosa (que apunta su DNS a
    127.0.0.1) de esta página; sin la comprobación, esa web podría leer el
    catálogo desde el navegador de cualquiera que tenga el servidor abierto.
    """

    def _own_hosts(self) -> set[str]:
        port = self.server.server_address[1]
        return {f"127.0.0.1:{port}", f"localhost:{port}"}

    def send_head(self):
        host = self.headers.get("Host", "")
        if host not in self._own_hosts():
            self.send_error(403, f"Host no permitido: {host or '(sin cabecera)'}")
            return None
        return super().send_head()

    def end_headers(self):
        # El sitio se regenera en el mismo directorio: el navegador debe revalidar cada
        # fichero (304 si no cambió) en vez de servir app.js o el manifiesto de su caché.
        self.send_header("Cache-Control", "no-cache")
        super().end_headers()

    def _reply_json(self, status: int, payload: dict) -> None:
        body = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()  # no Access-Control-* header: other origins get nothing
        self.wfile.write(body)

    def _check_headers(self, expected_type: str = "application/json") -> bool:
        """Checks common to every POST route; answers and returns False when one fails."""
        if self.headers.get("Host", "") not in self._own_hosts():
            self._reply_json(403, {"error": "host not allowed"})
            return False
        # A page in the same browser can send a POST here, so the request has to prove it comes
        # from this site: browsers always send Origin on a POST and a cross-site page cannot
        # forge it. Absent or foreign means refuse.
        origin = self.headers.get("Origin", "")
        if origin not in {f"http://{host}" for host in self._own_hosts()}:
            self._reply_json(403, {"error": "origin not allowed"})
            return False
        if self.headers.get("Sec-Fetch-Site", "same-origin") != "same-origin":
            self._reply_json(403, {"error": "cross-site request"})
            return False
        content_type = self.headers.get("Content-Type", "").split(";")[0].strip().lower()
        if content_type != expected_type:
            self._reply_json(415, {"error": f"send {expected_type}"})
            return False
        return True

    def _read_json(self, limit: int, parse_constant=lambda name: None):
        """The JSON body, read only when its Content-Length is 1 to `limit` bytes.

        Answers and returns `_REFUSED` when it is not.
        """
        try:
            length = int(self.headers.get("Content-Length", ""))
        except ValueError:
            self._reply_json(411, {"error": "Content-Length required"})
            return _REFUSED
        if not 0 < length <= limit:
            self._reply_json(413, {"error": f"body must be 1 to {limit} bytes"})
            return _REFUSED
        try:
            return json.loads(self.rfile.read(length), parse_constant=parse_constant)
        except ValueError:  # includes UnicodeDecodeError and json.JSONDecodeError
            self._reply_json(400, {"error": "invalid JSON"})
            return _REFUSED

    def _check_request(self) -> dict | None:
        """Common checks of the piece routes; answers and returns None when one fails.

        Returns the parsed body (an object with "piece" and "params").
        """
        if not self._check_headers():
            return None
        request = self._read_json(MAX_BODY)
        if request is _REFUSED:
            return None
        if not isinstance(request, dict) or set(request) != {"piece", "params"}:
            self._reply_json(400, {"error": 'send {"piece": ..., "params": {...}}'})
            return None
        return request

    def _new_piece(self) -> None:
        if not self._check_headers():
            return

        def refuse_constant(name):  # NaN and Infinity are not form values
            raise ValueError(name)

        request = self._read_json(MAX_NEW_BODY, refuse_constant)
        if request is _REFUSED:
            return
        lock = self.server.regen_lock  # one write or subprocess at a time, whichever route
        if not lock.acquire(blocking=False):
            return self._reply_json(429, {"error": "another operation is running; try again"})
        try:
            result = self.server.new_piece(request)
        except RequestError as error:
            return self._reply_json(error.status, {"error": str(error)})
        finally:
            lock.release()
        self._reply_json(200, result)

    def _plate_preset(self) -> None:
        if not self._check_headers():
            return
        request = self._read_json(MAX_BODY)
        if request is _REFUSED:
            return
        if not isinstance(request, dict) or set(request) != {"preset", "action"}:
            self._reply_json(400, {"error": 'send {"preset": ..., "action": ...}'})
            return
        preset, action = request.get("preset"), request.get("action")
        if preset not in PRESET_PLATES:
            self._reply_json(400, {"error": f"unknown plate preset: {preset}"})
            return
        if action not in ("open", "slice"):
            self._reply_json(400, {"error": "action must be 'open' or 'slice'"})
            return
        lock = self.server.regen_lock
        if not lock.acquire(blocking=False):
            return self._reply_json(429, {"error": "another rebuild is running; try again"})
        try:
            result = self.server.plate_preset(preset, action)
        except RequestError as error:
            return self._reply_json(error.status, {"error": str(error)})
        finally:
            lock.release()
        self._reply_json(200, result)

    def do_GET(self):
        parsed = urlsplit(self.path)
        if parsed.path not in (VERSIONS_PATH, TRASH_PATH, PROJECTS_PATH, STOCK_PATH):
            return super().do_GET()
        if self.headers.get("Host", "") not in self._own_hosts():
            return self._reply_json(403, {"error": "host not allowed"})
        if self.headers.get("Sec-Fetch-Site", "same-origin") != "same-origin":
            return self._reply_json(403, {"error": "cross-site request"})
        if parsed.path == TRASH_PATH:
            return self._reply_json(200, self.server.list_trash())
        if parsed.path == PROJECTS_PATH:
            return self._reply_json(200, self.server.list_projects())
        query = parse_qs(parsed.query)
        if parsed.path == STOCK_PATH:
            try:
                return self._reply_json(200, self.server.list_stock(query))
            except RequestError as error:
                return self._reply_json(error.status, {"error": str(error)})
        piece_values = query.get("piece") or []
        if len(piece_values) != 1 or not piece_values[0]:
            return self._reply_json(400, {"error": "piece query parameter required"})
        try:
            piece = _validate_piece_id(piece_values[0])
            result = self.server.list_versions(piece)
        except RequestError as error:
            return self._reply_json(error.status, {"error": str(error)})
        return self._reply_json(200, result)

    def _versions_save(self) -> None:
        if not self._check_headers():
            return
        request = self._read_json(MAX_BODY)
        if request is _REFUSED:
            return
        if not isinstance(request, dict) or not set(request).issubset({"piece", "note", "pinned"}):
            return self._reply_json(400, {"error": "invalid request body"})
        if "piece" not in request:
            return self._reply_json(400, {"error": "piece is required"})
        note = request.get("note", "")
        pinned = request.get("pinned", False)
        if not isinstance(note, str) or len(note) > MAX_NOTE_LEN:
            return self._reply_json(400, {"error": f"note must be <= {MAX_NOTE_LEN} chars"})
        if not isinstance(pinned, bool):
            return self._reply_json(400, {"error": "pinned must be a boolean"})
        try:
            piece = _validate_piece_id(request["piece"])
        except RequestError as error:
            return self._reply_json(error.status, {"error": str(error)})
        lock = self.server.regen_lock
        if not lock.acquire(blocking=False):
            return self._reply_json(429, {"error": "another operation is running; try again"})
        try:
            result = self.server.save_version(piece, note, pinned)
        except RequestError as error:
            return self._reply_json(error.status, {"error": str(error)})
        finally:
            lock.release()
        self._reply_json(200, result)

    def _versions_update(self) -> None:
        if not self._check_headers():
            return
        request = self._read_json(MAX_BODY)
        if request is _REFUSED:
            return
        allowed = {"piece", "version_id", "note", "pinned"}
        if not isinstance(request, dict) or not set(request).issubset(allowed):
            return self._reply_json(400, {"error": "invalid request body"})
        if "piece" not in request or "version_id" not in request:
            return self._reply_json(400, {"error": "piece and version_id are required"})
        note = request.get("note")
        pinned = request.get("pinned")
        if note is None and pinned is None:
            return self._reply_json(400, {"error": "send note or pinned"})
        if note is not None and (not isinstance(note, str) or len(note) > MAX_NOTE_LEN):
            return self._reply_json(400, {"error": f"note must be <= {MAX_NOTE_LEN} chars"})
        if pinned is not None and not isinstance(pinned, bool):
            return self._reply_json(400, {"error": "pinned must be a boolean"})
        try:
            piece = _validate_piece_id(request["piece"])
            version_id = _validate_version_id(request["version_id"])
        except RequestError as error:
            return self._reply_json(error.status, {"error": str(error)})
        lock = self.server.regen_lock
        if not lock.acquire(blocking=False):
            return self._reply_json(429, {"error": "another operation is running; try again"})
        try:
            result = self.server.update_version(piece, version_id, note, pinned)
        except RequestError as error:
            return self._reply_json(error.status, {"error": str(error)})
        finally:
            lock.release()
        self._reply_json(200, result)

    def _versions_diff(self) -> None:
        if not self._check_headers():
            return
        request = self._read_json(MAX_BODY)
        if request is _REFUSED:
            return
        allowed = {"piece", "version_id", "against"}
        if not isinstance(request, dict) or not set(request).issubset(allowed):
            return self._reply_json(400, {"error": "invalid request body"})
        if "piece" not in request or "version_id" not in request:
            return self._reply_json(400, {"error": "piece and version_id are required"})
        against = request.get("against")
        try:
            piece = _validate_piece_id(request["piece"])
            version_id = _validate_version_id(request["version_id"])
            if against is not None:
                against = _validate_version_id(against)
        except RequestError as error:
            return self._reply_json(error.status, {"error": str(error)})
        try:
            result = self.server.diff_version(piece, version_id, against)
        except RequestError as error:
            return self._reply_json(error.status, {"error": str(error)})
        self._reply_json(200, result)

    def _versions_preview(self) -> None:
        if not self._check_headers():
            return
        request = self._read_json(MAX_BODY)
        if request is _REFUSED:
            return
        if not isinstance(request, dict) or set(request) != {"piece", "version_id"}:
            return self._reply_json(400, {"error": 'send {"piece": ..., "version_id": ...}'})
        try:
            piece = _validate_piece_id(request["piece"])
            version_id = _validate_version_id(request["version_id"])
        except RequestError as error:
            return self._reply_json(error.status, {"error": str(error)})
        lock = self.server.regen_lock
        if not lock.acquire(blocking=False):
            return self._reply_json(429, {"error": "another rebuild is running; try again"})
        try:
            result = self.server.preview_version(
                piece, version_id, Path(self.directory) / "versions"
            )
        except RequestError as error:
            return self._reply_json(error.status, {"error": str(error)})
        finally:
            lock.release()
        self._reply_json(200, result)

    def _versions_restore(self) -> None:
        if not self._check_headers():
            return
        request = self._read_json(MAX_BODY)
        if request is _REFUSED:
            return
        allowed = {"piece", "version_id", "include_readme"}
        if not isinstance(request, dict) or not set(request).issubset(allowed):
            return self._reply_json(400, {"error": "invalid request body"})
        if "piece" not in request or "version_id" not in request:
            return self._reply_json(400, {"error": "piece and version_id are required"})
        include_readme = request.get("include_readme", False)
        if not isinstance(include_readme, bool):
            return self._reply_json(400, {"error": "include_readme must be a boolean"})
        try:
            piece = _validate_piece_id(request["piece"])
            version_id = _validate_version_id(request["version_id"])
        except RequestError as error:
            return self._reply_json(error.status, {"error": str(error)})
        lock = self.server.regen_lock
        if not lock.acquire(blocking=False):
            return self._reply_json(429, {"error": "another operation is running; try again"})
        try:
            result = self.server.restore_version(
                piece, version_id, include_readme, Path(self.directory)
            )
        except RequestError as error:
            return self._reply_json(error.status, {"error": str(error)})
        finally:
            lock.release()
        self._reply_json(200, result)

    def _validation_route(self) -> None:
        """POST /api/validation (report) and /api/validation/validate (accept)."""
        if not self._check_headers():
            return
        request = self._read_json(MAX_BODY)
        if request is _REFUSED:
            return
        validate = self.path == VALIDATION_VALIDATE_PATH
        allowed = {"piece", "params", "note", "override"} if validate else {"piece", "params"}
        if (
            not isinstance(request, dict)
            or not {"piece", "params"}.issubset(request)
            or not set(request) <= allowed
        ):
            return self._reply_json(400, {"error": "invalid request body"})
        note = request.get("note", "")
        override = request.get("override", False)
        if not isinstance(note, str) or len(note) > MAX_NOTE_LEN:
            return self._reply_json(400, {"error": f"note must be <= {MAX_NOTE_LEN} chars"})
        if not isinstance(override, bool):
            return self._reply_json(400, {"error": "override must be a boolean"})
        try:
            piece, params = validate_request(request["piece"], request["params"])
        except RequestError as error:
            return self._reply_json(error.status, {"error": str(error)})
        lock = self.server.regen_lock
        if not lock.acquire(blocking=False):
            return self._reply_json(429, {"error": "another operation is running; try again"})
        try:
            result = self.server.validation(
                "validate" if validate else "status", piece, params, note, override
            )
        except RequestError as error:
            payload = {"error": str(error)}
            if getattr(error, "report", None):
                payload["report"] = error.report
            return self._reply_json(error.status, payload)
        finally:
            lock.release()
        self._reply_json(200, result)

    def _feather_stl_route(self) -> None:
        """POST /api/feather/stl: STL download for the opt-in FEAther panel."""
        if not self._check_headers():
            return
        request = self._read_json(MAX_BODY)
        if request is _REFUSED:
            return
        required = {"piece", "params"}
        if not isinstance(request, dict) or not required <= set(request) <= required | {"block"}:
            return self._reply_json(
                400, {"error": 'send {"piece": ..., "params": {...}, "block": optional}'}
            )
        block = request.get("block")
        if "block" in request and not isinstance(block, str):
            return self._reply_json(400, {"error": "block must be a string"})
        try:
            piece, params = validate_request(request["piece"], request["params"])
        except RequestError as error:
            return self._reply_json(error.status, {"error": str(error)})
        lock = self.server.regen_lock
        if not lock.acquire(blocking=False):
            return self._reply_json(429, {"error": "another operation is running; try again"})
        try:
            filename, fingerprint, data = self.server.feather_stl(piece, params, block)
        except RequestError as error:
            return self._reply_json(error.status, {"error": str(error)})
        finally:
            lock.release()
        self.send_response(200)
        self.send_header("Content-Type", "model/stl")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Content-Disposition", f'attachment; filename="{filename}"')
        self.send_header("X-Light-Cad-Fingerprint", fingerprint)
        self.end_headers()
        self.wfile.write(data)

    def _trash_route(self) -> None:
        """POST /api/trash, /api/trash/restore and /api/trash/empty: strict one-key bodies."""
        if not self._check_headers():
            return
        request = self._read_json(MAX_BODY)
        if request is _REFUSED:
            return
        keys = {TRASH_PATH: "piece", TRASH_RESTORE_PATH: "id", TRASH_EMPTY_PATH: "confirm"}
        key = keys[self.path]
        if not isinstance(request, dict) or set(request) != {key}:
            return self._reply_json(400, {"error": f'send {{"{key}": ...}}'})
        if self.path == TRASH_EMPTY_PATH and request["confirm"] != "empty":
            return self._reply_json(400, {"error": 'confirm must be "empty"'})
        lock = self.server.regen_lock
        if not lock.acquire(blocking=False):
            return self._reply_json(429, {"error": "another operation is running; try again"})
        try:
            if self.path == TRASH_PATH:
                result = self.server.trash_piece(request["piece"], Path(self.directory))
            elif self.path == TRASH_RESTORE_PATH:
                result = self.server.restore_trash(request["id"], Path(self.directory))
            else:
                result = self.server.empty_trash()
        except RequestError as error:
            return self._reply_json(error.status, {"error": str(error)})
        finally:
            lock.release()
        self._reply_json(200, result)

    def _library_export(self) -> None:
        """POST /api/library/export: the whole library as a ZIP download."""
        if not self._check_headers():
            return
        request = self._read_json(MAX_BODY)
        if request is _REFUSED:
            return
        if (
            not isinstance(request, dict)
            or set(request) != {"exports"}
            or not isinstance(request["exports"], bool)
        ):
            return self._reply_json(400, {"error": 'send {"exports": true or false}'})
        lock = self.server.regen_lock
        if not lock.acquire(blocking=False):
            return self._reply_json(429, {"error": "another operation is running; try again"})
        with tempfile.TemporaryDirectory(prefix="light-cad-backup-") as folder:
            target = Path(folder) / "library.zip"
            try:
                self.server.export_library(target, request["exports"])
            except RequestError as error:
                return self._reply_json(error.status, {"error": str(error)})
            finally:
                lock.release()
            name = f"light-cad-library-{time.strftime('%Y-%m-%d-%H%M%S')}.zip"
            self.send_response(200)
            self.send_header("Content-Type", "application/zip")
            self.send_header("Content-Length", str(target.stat().st_size))
            self.send_header("Content-Disposition", f'attachment; filename="{name}"')
            self.end_headers()
            with target.open("rb") as handle:
                shutil.copyfileobj(handle, self.wfile, 2**20)

    def _receive_file(self, target: Path, limit: int) -> bool:
        """Stream a body of 1 to `limit` bytes into `target`; answers and returns False if not."""
        try:
            length = int(self.headers.get("Content-Length", ""))
        except ValueError:
            self._reply_json(411, {"error": "Content-Length required"})
            return False
        if not 0 < length <= limit:
            self._reply_json(413, {"error": f"body must be 1 to {limit} bytes"})
            return False
        with target.open("wb") as handle:
            while length:
                chunk = self.rfile.read(min(length, 2**20))
                if not chunk:
                    self._reply_json(400, {"error": "the upload was cut short"})
                    return False
                handle.write(chunk)
                length -= len(chunk)
        return True

    def _library_upload(self) -> None:
        """POST /api/library/inspect and /api/library/restore: the body is the ZIP."""
        if not self._check_headers("application/zip"):
            return
        with tempfile.TemporaryDirectory(prefix="light-cad-backup-") as folder:
            upload = Path(folder) / "upload.zip"
            if not self._receive_file(upload, MAX_BACKUP_BODY):
                return
            status, result = self._run_upload(upload)
        self._reply_json(status, result)  # after the temporary file is gone

    def _run_upload(self, upload: Path) -> tuple[int, dict]:
        lock = self.server.regen_lock
        if not lock.acquire(blocking=False):
            return 429, {"error": "another operation is running; try again"}
        try:
            if self.path == LIBRARY_INSPECT_PATH:
                return 200, self.server.inspect_backup(upload)
            return 200, self.server.restore_library(upload)
        except RequestError as error:
            return error.status, {"error": str(error)}
        finally:
            lock.release()

    def _project_or_variant_route(self) -> None:
        if not self._check_headers():
            return
        request = self._read_json(MAX_BODY)
        if request is _REFUSED:
            return
        if not isinstance(request, dict):
            return self._reply_json(400, {"error": "body must be a JSON object"})
        allowed_keys = {
            PROJECTS_PATH: {"name", "description", "slug"},
            PROJECTS_UPDATE_PATH: {"id", "name", "description"},
            PROJECTS_DELETE_PATH: {"id"},
            VARIANTS_CREATE_PATH: {
                "project", "name", "template", "parameters", "locked", "notes", "slug"
            },
            VARIANTS_UPDATE_PATH: {"piece", "name", "parameters", "locked", "notes"},
            VARIANTS_DUPLICATE_PATH: {"piece", "project", "name", "notes", "slug"},
            VARIANTS_DELETE_PATH: {"piece"},
        }[self.path]
        extra = set(request) - allowed_keys
        if extra:
            return self._reply_json(400, {"error": f"unknown keys: {', '.join(sorted(extra))}"})
        lock = self.server.regen_lock
        if not lock.acquire(blocking=False):
            return self._reply_json(429, {"error": "another operation is running; try again"})
        site_dir = Path(self.directory)
        try:
            if self.path == PROJECTS_PATH:
                result = self.server.create_project(request, site_dir)
            elif self.path == PROJECTS_UPDATE_PATH:
                result = self.server.update_project(request, site_dir)
            elif self.path == PROJECTS_DELETE_PATH:
                result = self.server.delete_project(request, site_dir)
            elif self.path == VARIANTS_CREATE_PATH:
                result = self.server.create_variant(request, site_dir)
            elif self.path == VARIANTS_UPDATE_PATH:
                result = self.server.update_variant(request, site_dir)
            elif self.path == VARIANTS_DUPLICATE_PATH:
                result = self.server.duplicate_variant(request, site_dir)
            else:
                result = self.server.delete_variant(request, site_dir)
        except RequestError as error:
            return self._reply_json(error.status, {"error": str(error)})
        finally:
            lock.release()
        self._reply_json(200, result)

    def _stock_route(self) -> None:
        if not self._check_headers():
            return

        def refuse_constant(name):  # NaN and Infinity are not valid stock values
            raise ValueError(name)

        request = self._read_json(MAX_STOCK_BODY, refuse_constant)
        if request is _REFUSED:
            return
        if not isinstance(request, dict):
            return self._reply_json(400, {"error": "body must be a JSON object"})
        lock = self.server.regen_lock
        if not lock.acquire(blocking=False):
            return self._reply_json(429, {"error": "another operation is running; try again"})
        try:
            if self.path == STOCK_SAVE_PATH:
                result = self.server.save_stock(request)
            else:
                result = self.server.delete_stock(request)
        except RequestError as error:
            return self._reply_json(error.status, {"error": str(error)})
        finally:
            lock.release()
        self._reply_json(200, result)

    def do_POST(self):
        if self.path in (STOCK_SAVE_PATH, STOCK_DELETE_PATH):
            return self._stock_route()
        if self.path in (
            PROJECTS_PATH,
            PROJECTS_UPDATE_PATH,
            PROJECTS_DELETE_PATH,
            VARIANTS_CREATE_PATH,
            VARIANTS_UPDATE_PATH,
            VARIANTS_DUPLICATE_PATH,
            VARIANTS_DELETE_PATH,
        ):
            return self._project_or_variant_route()
        if self.path == FEATHER_STL_PATH:
            return self._feather_stl_route()
        if self.path in (VALIDATION_PATH, VALIDATION_VALIDATE_PATH):
            return self._validation_route()
        if self.path in (TRASH_PATH, TRASH_RESTORE_PATH, TRASH_EMPTY_PATH):
            return self._trash_route()
        if self.path == LIBRARY_EXPORT_PATH:
            return self._library_export()
        if self.path in (LIBRARY_INSPECT_PATH, LIBRARY_RESTORE_PATH):
            return self._library_upload()
        if self.path == NEW_PIECE_PATH:
            return self._new_piece()
        if self.path == PLATE_PRESET_PATH:
            return self._plate_preset()
        if self.path == VERSIONS_SAVE_PATH:
            return self._versions_save()
        if self.path == VERSIONS_UPDATE_PATH:
            return self._versions_update()
        if self.path == VERSIONS_DIFF_PATH:
            return self._versions_diff()
        if self.path == VERSIONS_PREVIEW_PATH:
            return self._versions_preview()
        if self.path == VERSIONS_RESTORE_PATH:
            return self._versions_restore()
        if self.path not in (API_PATH, STUDIO_PATH, SLICE_PATH):
            return self._reply_json(404, {"error": "not found"})
        request = self._check_request()
        if request is None:
            return
        try:
            piece, params = validate_request(request["piece"], request["params"])
            if self.path == SLICE_PATH and request["params"]:
                # A regenerated variant is not sliced: the plate would not match what is shown.
                raise RequestError("solo se lamina con los valores del script", 422)
        except RequestError as error:
            return self._reply_json(error.status, {"error": str(error)})
        lock = self.server.regen_lock  # one subprocess at a time, whichever route
        if not lock.acquire(blocking=False):
            return self._reply_json(429, {"error": "another rebuild is running; try again"})
        try:
            if self.path == API_PATH:
                result = self.server.regenerate(piece, params, Path(self.directory) / "regen")
            elif self.path == STUDIO_PATH:
                result = self.server.open_in_studio(piece, params)
            else:
                result = self.server.slice_piece(piece)
        except RequestError as error:
            return self._reply_json(error.status, {"error": str(error)})
        finally:
            lock.release()
        self._reply_json(200, result)


def make_server(
    host: str,
    port: int,
    directory: Path,
    regenerate=run_regeneration,
    open_in_studio=run_open_in_studio,
    slice_piece=run_slice,
    new_piece=run_new_piece,
    plate_preset=run_plate_preset,
    list_versions=run_list_versions,
    save_version=run_save_version,
    update_version=run_update_version,
    diff_version=run_diff_version,
    preview_version=run_preview_version,
    restore_version=run_restore_version,
    trash_piece=run_trash_piece,
    list_trash=run_list_trash,
    restore_trash=run_restore_trash,
    empty_trash=run_empty_trash,
    validation=run_validation,
    feather_stl=run_feather_stl,
    list_projects_fn=run_list_projects,
    create_project_fn=run_create_project,
    update_project_fn=run_update_project,
    delete_project_fn=run_delete_project,
    create_variant_fn=run_create_variant,
    update_variant_fn=run_update_variant,
    duplicate_variant_fn=run_duplicate_variant,
    delete_variant_fn=run_delete_variant,
    export_library=run_export_library,
    inspect_backup=run_inspect_backup,
    restore_library=run_restore_library,
    list_stock_fn=run_list_stock,
    save_stock_fn=run_save_stock,
    delete_stock_fn=run_delete_stock,
) -> ThreadingHTTPServer:
    """Servidor estático de la stdlib atado a `directory` y a su cabecera Host.

    `regenerate(piece, params, regen_dir)` atiende POST /api/regenerate y
    `open_in_studio(piece, params)` POST /api/open-in-studio, una vez validada la petición;
    `slice_piece(piece)` POST /api/slice, `new_piece(request)` POST /api/new-piece (recibe el JSON
    sin validar: lo valida él); los tests los sustituyen para no lanzar el subproceso.
    """
    handler = partial(CatalogHandler, directory=str(directory))
    try:
        server = ThreadingHTTPServer((host, port), handler)
    except OSError as error:
        # En Windows, ocupar el puerto de otra app da EACCES (10013); EADDRINUSE
        # (10048) aparece en otros casos. Puertos <1024 sí son un problema real
        # de permisos.
        if error.errno == errno.EADDRINUSE or (error.errno == errno.EACCES and port >= 1024):
            raise SystemExit(
                f"El puerto {port} ya está en uso; prueba --port {port + 1}"
            ) from error
        raise
    server.regenerate = regenerate
    server.open_in_studio = open_in_studio
    server.slice_piece = slice_piece
    server.new_piece = new_piece
    server.plate_preset = plate_preset
    server.list_versions = list_versions
    server.save_version = save_version
    server.update_version = update_version
    server.diff_version = diff_version
    server.preview_version = preview_version
    server.restore_version = restore_version
    server.trash_piece = trash_piece
    server.list_trash = list_trash
    server.restore_trash = restore_trash
    server.empty_trash = empty_trash
    server.validation = validation
    server.feather_stl = feather_stl
    server.list_projects = list_projects_fn
    server.create_project = create_project_fn
    server.update_project = update_project_fn
    server.delete_project = delete_project_fn
    server.create_variant = create_variant_fn
    server.update_variant = update_variant_fn
    server.duplicate_variant = duplicate_variant_fn
    server.delete_variant = delete_variant_fn
    server.export_library = export_library
    server.inspect_backup = inspect_backup
    server.restore_library = restore_library
    server.list_stock = list_stock_fn
    server.save_stock = save_stock_fn
    server.delete_stock = delete_stock_fn
    server.regen_lock = threading.Lock()  # one rebuild at a time
    return server


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--host", default=DEFAULT_HOST, help="solo acepta localhost")
    parser.add_argument("--port", type=int, default=DEFAULT_PORT)
    parser.add_argument(
        "--rebuild", action="store_true", help="regenera el catálogo antes de servir"
    )
    args = parser.parse_args()

    if args.host not in LOOPBACK:
        raise SystemExit(f"El catálogo solo puede escuchar en localhost, no en {args.host}")

    directory = ensure_site(rebuild=args.rebuild)
    stale = stale_sources(directory)
    if stale:
        newest = stale[-1]
        print(
            f"Aviso: {len(stale)} fuentes más nuevas que el sitio "
            f"(p. ej. {newest.relative_to(ROOT)}); sirve con --rebuild para regenerarlo."
        )
    server = make_server(args.host, args.port, directory)
    print(f"Catálogo en http://{args.host}:{args.port}/  (Ctrl+C para parar)")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nParado.")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
