"""Servidor del visor 3D (ocp_viewer) que solo acepta conexiones de su propia página.

Equivale a `python -m ocp_viewer`, con una restricción: el WebSocket del visor solo acepta
el origen de su propia página (http://127.0.0.1:<puerto> o http://localhost:<puerto>) y a
los clientes sin cabecera Origin, que son los scripts de Python. ocp_viewer no comprueba
el origen y deja a cualquier cliente escribir un fichero en la ruta que quiera (mensaje
`screenshot`), así que sin esto una web abierta en el navegador podría escribir en disco
mientras el visor está corriendo.

Uso (lo arrancan scripts/view.py y .claude/launch.json):
    python scripts/viewer_server.py --host 127.0.0.1 --port 3939
"""

import argparse
import sys

import ocp_viewer.server as viewer_server
from ocp_viewer.__main__ import main

LOOPBACK = ("127.0.0.1", "localhost", "::1")  # el visor no se expone a la red
DEFAULT_PORT = 3939


def allowed_origins(port: int) -> list[str | None]:
    """Orígenes que pueden abrir el WebSocket; None es el cliente sin Origin (Python)."""
    return [f"http://127.0.0.1:{port}", f"http://localhost:{port}", None]


def restrict_origins(port: int) -> None:
    """Hace que el servidor del visor se cree con `origins=`, que ocp_viewer no pasa."""
    create = viewer_server.websocket_server

    def with_origins(*args, **kwargs):
        return create(*args, origins=allowed_origins(port), **kwargs)

    viewer_server.websocket_server = with_origins


def parse_endpoint(argv: list[str]) -> tuple[str, int]:
    """Host y puerto de la línea de comandos; el resto de opciones son de ocp_viewer."""
    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=DEFAULT_PORT)
    known, _ = parser.parse_known_args(argv)
    return known.host, known.port


if __name__ == "__main__":
    host, port = parse_endpoint(sys.argv[1:])
    if host not in LOOPBACK:
        raise SystemExit(f"El visor solo puede escuchar en localhost, no en {host}")
    restrict_origins(port)
    sys.argv[0] = "ocp_viewer"
    main()
