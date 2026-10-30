"""Sirve el catálogo web en artifacts/web/ solo por localhost.

Arranca el build si hace falta (o con --rebuild) y levanta el http.server de la
stdlib en 127.0.0.1:3940. No hay rutas propias ni API: todo lo que se sirve es
fichero estático generado por scripts/build_catalog.py, así que la superficie de
red es la del handler estático de Python, con dos cortapisas:

- solo acepta conexiones de localhost (el repo es privado, decisión 2026-10-23,
  igual que el visor de scripts/viewer_server.py);
- rechaza las peticiones cuya cabecera `Host` no sea la de su propia dirección,
  para que una web externa no pueda reclamar el sitio con un ataque DNS rebinding.

Si el sitio es más viejo que las piezas o los docs, lo avisa al arrancar; la
reconstrucción es --rebuild, para que sirviendo no se pague el build de build123d.

Uso:
    python scripts/serve_catalog.py [--rebuild] [--host 127.0.0.1] [--port 3940]
"""

import argparse
import errno
import sys
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

# Permite importar common/ al ejecutar el script directamente.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from common.parts import ROOT

# Solo IPv4 de loopback: el servidor no escucha en IPv6, y aceptar "::1" aquí
# daría un error de bind poco claro en vez de uno entendible.
LOOPBACK = ("127.0.0.1", "localhost")
DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 3940
SITE = ROOT / "artifacts" / "web"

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


class CatalogHandler(SimpleHTTPRequestHandler):
    """Handler estático que solo responde a su propia cabecera `Host`.

    El `Host` es lo único que distingue una web maliciosa (que apunta su DNS a
    127.0.0.1) de esta página; sin la comprobación, esa web podría leer el
    catálogo desde el navegador de cualquiera que tenga el servidor abierto.
    """

    def send_head(self):
        host = self.headers.get("Host", "")
        port = self.server.server_address[1]
        allowed = {f"127.0.0.1:{port}", f"localhost:{port}"}
        if host not in allowed:
            self.send_error(403, f"Host no permitido: {host or '(sin cabecera)'}")
            return None
        return super().send_head()

    def end_headers(self):
        # El sitio se regenera en el mismo directorio: el navegador debe revalidar cada
        # fichero (304 si no cambió) en vez de servir app.js o el manifiesto de su caché.
        self.send_header("Cache-Control", "no-cache")
        super().end_headers()


def make_server(host: str, port: int, directory: Path) -> ThreadingHTTPServer:
    """Servidor estático de la stdlib atado a `directory` y a su cabecera Host."""
    handler = partial(CatalogHandler, directory=str(directory))
    try:
        return ThreadingHTTPServer((host, port), handler)
    except OSError as error:
        # En Windows, ocupar el puerto de otra app da EACCES (10013); EADDRINUSE
        # (10048) aparece en otros casos. Puertos <1024 sí son un problema real
        # de permisos.
        if error.errno == errno.EADDRINUSE or (
            error.errno == errno.EACCES and port >= 1024
        ):
            raise SystemExit(
                f"El puerto {port} ya está en uso; prueba --port {port + 1}"
            ) from error
        raise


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
