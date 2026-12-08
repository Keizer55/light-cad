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
  (`common.parts.validate_request`), con valores numéricos dentro de sus límites; nada de
  la petición llega a ningún código ni ruta salvo como número;
- cada una corre en un subproceso (`scripts/regenerate.py`, `scripts/plate.py --request`) con
  tiempo límite, de una en una, y escribe solo bajo `<sitio>/regen/` (artifacts/web/regen/) o
  artifacts/plates/catalog/, nunca en exports/ ni en un script de pieza; el ejecutable que se
  abre es el de `common.bambu.find_studio`, nunca uno que diga la petición.

`POST /api/new-piece` (decisión 2026-12-02) escribe el borrador de una pieza nueva desde el
formulario «Nueva pieza»: `projects/<slug>/README.md`, las imágenes y los modelos 3D de
`modelos/` (2026-12-04), nada más (sin script), con `common/newpiece.py`. No ejecuta nada, pero
escribe en projects/, así que pasa por las mismas comprobaciones de `Host`, `Origin`,
`Sec-Fetch-Site` y `Content-Type`; solo cambia el tope del cuerpo (MAX_NEW_BODY, con las imágenes
y los modelos en base64, frente a los 4096 bytes de las otras rutas), y se comprueba con
`Content-Length` antes de leer. El esquema es estricto, el slug no puede ser una ruta, el nombre de
cada fichero lo genera el servidor, y nunca sobrescribe una carpeta existente.

Si el sitio es más viejo que las piezas o los docs, lo avisa al arrancar; la
reconstrucción es --rebuild, para que sirviendo no se pague el build de build123d.

Uso:
    python scripts/serve_catalog.py [--rebuild] [--host 127.0.0.1] [--port 3940]
"""

import argparse
import errno
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

# Permite importar common/ al ejecutar el script directamente.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from common.bambu import SLICE_TIMEOUT
from common.newpiece import MAX_BODY as NEW_PIECE_MAX_BODY
from common.newpiece import NewPieceError, create_draft
from common.parts import ROOT, RequestError, validate_request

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
PRESET_PLATES = {
    "calibration": ("calibration-holes", "calibration-clearance", "calibration-walls"),
}
MAX_BODY = 4096  # bytes; a request is a piece name and a handful of numbers
MAX_NEW_BODY = NEW_PIECE_MAX_BODY  # bytes; images and 3D models as base64 plus the form text
PROJECTS = ROOT / "projects"
REGEN_TIMEOUT = 120  # seconds for one rebuild
REGEN_KEEP = 40  # rebuilds kept under <site>/regen/ (the oldest are deleted)
WORKER = ROOT / "scripts" / "regenerate.py"
# Environment variables the worker gets: what Python needs to start, and nothing else (no
# secrets or tokens that happen to be set in this shell).
WORKER_ENV = ("SYSTEMROOT", "PATH", "TEMP", "TMP", "HOME", "USERPROFILE", "LOCALAPPDATA")
# The plate worker also has to find and start Bambu Studio (common/bambu.py).
STUDIO_ENV = WORKER_ENV + ("BAMBU_STUDIO", "PROGRAMFILES", "PROGRAMFILES(X86)", "APPDATA")
PLATE_WORKER = ROOT / "scripts" / "plate.py"
PLATES = ROOT / "artifacts" / "plates" / "catalog"
SLICE_WORKER = ROOT / "scripts" / "slice.py"
SLICES = ROOT / "artifacts" / "slices"
SLICE_MARGIN = 60  # s, on top of common.bambu.SLICE_TIMEOUT, for the build and the profiles
SLICE_LOG_LINES = 20  # lines of the worker's output returned with the reports

# Fuentes que build_catalog.py copia al sitio; si alguna es más nueva que el
# manifiesto generado, el sitio está obsoleto.
SOURCE_DIRS = ("web", "projects", "docs", "artifacts/anatomy")


def _build_catalog(out: Path) -> None:
    """Importa y ejecuta el builder. Import tardío: arrastra build123d y Pillow,
    y solo hacen falta cuando hay que construir."""
    from scripts.build_catalog import build_catalog

    build_catalog(out)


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
    folders = [ROOT / "projects" / piece, ROOT / "common"]
    return [
        (path.parent.name, path.name, path.stat().st_size, path.stat().st_mtime_ns)
        for folder in folders
        for path in sorted(folder.iterdir())
        if path.is_file() and path.suffix in {".py", ".md"}
    ]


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
    """Write the draft of a new piece (common/newpiece.py); returns where it was saved.

    Raises RequestError with the status to answer with when the request is refused.
    """
    try:
        return create_draft(request, projects_dir)
    except NewPieceError as error:
        raise RequestError(str(error), error.status) from error


def _prune(regen_dir: Path) -> None:
    """Keep the newest REGEN_KEEP rebuilds."""
    folders = [
        path
        for piece in regen_dir.iterdir()
        if piece.is_dir() and not piece.is_symlink()
        for path in piece.iterdir()
        if path.is_dir() and not path.is_symlink()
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

    def _check_headers(self) -> bool:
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
        if content_type != "application/json":
            self._reply_json(415, {"error": "send application/json"})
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

    def do_POST(self):
        if self.path == NEW_PIECE_PATH:
            return self._new_piece()
        if self.path == PLATE_PRESET_PATH:
            return self._plate_preset()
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
