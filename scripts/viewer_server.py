"""Servidor del visor 3D (ocp_viewer) que solo acepta conexiones de su propia página.

Equivale a `python -m ocp_viewer`, con una restricción: el WebSocket del visor solo acepta
el origen de su propia página (http://127.0.0.1:<puerto> o http://localhost:<puerto>) y a
los clientes sin cabecera Origin, que son los scripts de Python. ocp_viewer no comprueba
el origen y deja a cualquier cliente escribir un fichero en la ruta que quiera (mensaje
`screenshot`), así que sin esto una web abierta en el navegador podría escribir en disco
mientras el visor está corriendo.

Además corrige una carrera de la página del visor: dibuja el logo (splash) en el evento `load` de
la ventana, y si el modelo llega antes de que termine de cargar, el logo lo tapa. Aquí la página
no dibuja el logo si ya ha recibido un modelo.

Y recuerda lo último que se le envió: cada página que se abre o se reconecta recibe la pieza
actual al registrarse. Sin esto, la pieza se manda a la última página registrada y una pestaña
vieja que se reconecta, o una nueva que tarda en abrirse, se queda con el logo.

Uso (lo arrancan scripts/view.py y .claude/launch.json):
    python scripts/viewer_server.py --host 127.0.0.1 --port 3939
"""

import argparse
import dataclasses
import sys
import weakref

import ocp_viewer.server as viewer_server
import ocp_viewer.server.sockets as viewer_sockets
from ocp_viewer.__main__ import main
from ocp_viewer.server.viewer import Viewer
from websockets.datastructures import Headers

LOOPBACK = ("127.0.0.1", "localhost", "::1")  # el visor no se expone a la red
DEFAULT_PORT = 3939

# La página dibuja el logo en `onload`; con la guarda, solo si no ha llegado ya un modelo.
SPLASH_ON_LOAD = 'onload="showViewer()"'
SPLASH_GUARDED = 'onload="window.__ocpModelShown || showViewer()"'
MODEL_FLAG_SCRIPT = (
    "<script>window.addEventListener('message', function (event) {"
    " try {"
    " var message = typeof event.data === 'string' ? JSON.parse(event.data) : event.data;"
    " if (message && message.type === 'data') { window.__ocpModelShown = true; }"
    " } catch (error) {}"
    " });</script>"
)


def allowed_origins(port: int) -> list[str | None]:
    """Orígenes que pueden abrir el WebSocket; None es el cliente sin Origin (Python)."""
    return [f"http://127.0.0.1:{port}", f"http://localhost:{port}", None]


def restrict_origins(port: int) -> None:
    """Hace que el servidor del visor se cree con `origins=`, que ocp_viewer no pasa."""
    create = viewer_server.websocket_server

    def with_origins(*args, **kwargs):
        return create(*args, origins=allowed_origins(port), **kwargs)

    viewer_server.websocket_server = with_origins


def guard_splash_page(html: str) -> str:
    """La página del visor sin la carrera entre el logo y el primer modelo."""
    if SPLASH_ON_LOAD not in html or "</head>" not in html:
        print("Aviso: la página del visor ha cambiado; el logo puede tapar la pieza al cargar.")
        return html
    html = html.replace(SPLASH_ON_LOAD, SPLASH_GUARDED, 1)
    return html.replace("</head>", MODEL_FLAG_SCRIPT + "</head>", 1)


def guard_splash() -> None:
    """Hace que el servidor sirva la página con `guard_splash_page` aplicada."""
    original = viewer_server.respond

    def respond(viewer, request):
        response = original(viewer, request)
        if response is None or request.path.partition("?")[0] != "/viewer":
            return response
        body = guard_splash_page(response.body.decode("utf-8")).encode("utf-8")
        headers = Headers(
            [(k, v) for k, v in response.headers.raw_items() if k.lower() != "content-length"]
        )
        headers["Content-Length"] = str(len(body))
        return dataclasses.replace(response, headers=headers, body=body)

    viewer_server.respond = respond


def replay_last_model() -> None:
    """Hace que cada página que se registra reciba la configuración y la pieza más recientes."""

    def remember(kind, original):
        def wrapper(viewer, ws, payload):
            viewer.__dict__.setdefault("last_sent", {})[kind] = payload
            return original(viewer, ws, payload)

        return wrapper

    viewer_sockets._config = remember("config", viewer_sockets._config)
    viewer_sockets._model = remember("model", viewer_sockets._model)

    def get_browser(self):
        return self.__dict__.get("_browser")

    def set_browser(self, ws):
        self.__dict__["_browser"] = ws
        # Cada página recibe la pieza una sola vez, al registrarse. Las páginas vuelven a
        # asignarse como `browser` con cada informe de estado, y repetirla en cada una haría que
        # dos pestañas abiertas se la devolvieran sin parar.
        replayed = self.__dict__.setdefault("replayed", weakref.WeakSet())
        if ws is None or ws in replayed:
            return
        replayed.add(ws)
        for kind in ("config", "model"):
            payload = self.__dict__.get("last_sent", {}).get(kind)
            if payload is None:
                continue
            try:
                ws.send(payload)
            except Exception:  # noqa: BLE001  la página se fue mientras se registraba
                return

    Viewer.browser = property(get_browser, set_browser)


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
    guard_splash()
    replay_last_model()
    sys.argv[0] = "ocp_viewer"
    main()
