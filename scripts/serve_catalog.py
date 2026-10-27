"""Sirve el catálogo web en artifacts/web/ solo por localhost.

Arranca el build si hace falta (o con --rebuild) y levanta el http.server de la
stdlib en 127.0.0.1:3940. No hay rutas propias ni API: todo lo que se sirve es
fichero estático generado por scripts/build_catalog.py, así que la superficie de
red es la del handler estático de Python.

El catálogo no se expone a la red: el repo es privado (decisión 2026-10-23), igual
que el visor de scripts/viewer_server.py.

Uso:
    python scripts/serve_catalog.py [--rebuild] [--host 127.0.0.1] [--port 3940]
"""

import argparse
import sys
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

# Permite importar common/ al ejecutar el script directamente.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from common.parts import ROOT

LOOPBACK = ("127.0.0.1", "localhost", "::1")  # el catálogo no se expone a la red
DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 3940
SITE = ROOT / "artifacts" / "web"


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


def make_server(host: str, port: int, directory: Path) -> ThreadingHTTPServer:
    """Servidor estático de la stdlib atado a `directory`."""
    handler = partial(SimpleHTTPRequestHandler, directory=str(directory))
    return ThreadingHTTPServer((host, port), handler)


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
