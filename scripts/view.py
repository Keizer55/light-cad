"""Visor 3D interactivo de una pieza en el navegador (paquete ocp_viewer).

Ejecutar desde la raíz del repo:
    python scripts/view.py lotus11-rear-wheel

Arranca el servidor del visor si nadie escucha en el puerto 3939, abre el
navegador en su página y envía la pieza. El servidor descarta los modelos que
llegan sin pestaña abierta, así que se reintenta hasta que hay un navegador
detrás. El visor escucha solo en 127.0.0.1 y se queda corriendo; --stop lo para.
"""

import argparse
import os
import signal
import socket
import subprocess
import sys
import time
import webbrowser
from dataclasses import dataclass
from pathlib import Path

# Permite importar common/ al ejecutar el script directamente.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from ocp_viewer import show, status

from common.parts import ROOT, load_assembly, load_part

HOST = "127.0.0.1"  # solo localhost: el visor no se expone a la red
PORT = 3939  # puerto fijo, el mismo que .claude/launch.json
URL = f"http://{HOST}:{PORT}/viewer"
SERVER = ROOT / "scripts" / "viewer_server.py"  # ocp_viewer limitado a su propio origen
LOG_DIR = ROOT / "artifacts" / "logs"
LOG = LOG_DIR / "ocp-viewer.log"  # salida del servidor que arranca este script
PID = LOG_DIR / "ocp-viewer.pid"
DROPPED = "No browser registered"  # el servidor dice que el modelo no llegó a nadie
REGISTERED = "Browser as viewer client registered"  # el servidor dice que una página se ha abierto

START_TIMEOUT = 20  # s, a esperar a que el servidor abra el puerto
PAGE_TIMEOUT = 30  # s, a esperar a que la pestaña recién abierta se registre en el servidor
PROBE_TIMEOUT = 15  # s, a esperar a que el sistema diga qué proceso es un pid
SEND_TIMEOUT = 1  # s, a esperar a que el servidor diga si ha descartado el modelo
RENDER_TIMEOUT = 3  # s, a esperar a que el navegador pase a dibujar
RETRY_DELAY = 1.5  # s, entre intentos mientras la página carga
GRACE = 2  # s, margen para cargar la página cuando no vemos el log del servidor
ATTEMPTS = 5  # intentos de envío


@dataclass
class Scene:
    """Lo que se envía al visor: uno o varios objetos con su nombre y su aspecto."""

    objects: list
    names: list[str]
    colors: list[str] | None = None
    alphas: list[float] | None = None
    explode: bool = False


def make_scene(piece: str, script: str | None, explode: bool) -> Scene:
    """Los bloques de la pieza por separado si su script define `assembly()`, o la pieza entera."""
    assembly = load_assembly(piece, script)
    if assembly is None:
        if explode:
            print(f"{piece} no define assembly(): no hay bloques que separar, la envío entera.")
        return Scene([load_part(piece, script)], [piece])

    names = list(assembly.shapes)
    colors = [assembly.colors[name] for name in names] if assembly.colors else None
    alphas = [assembly.alphas.get(name, 1.0) for name in names] if assembly.alphas else None
    return Scene(list(assembly.shapes.values()), names, colors, alphas, explode)


def viewer_up() -> bool:
    """¿Hay algo escuchando en el puerto del visor?"""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.settimeout(0.5)
        return sock.connect_ex((HOST, PORT)) == 0


def start_viewer() -> int:
    """Arranca scripts/viewer_server.py por detrás, con la salida en el log.

    Sin ventana ni consola: lo que se ve es la página. Devuelve el pid.
    """
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    kwargs = {}
    if sys.platform == "win32":
        kwargs["creationflags"] = (
            subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP
        )
    else:
        kwargs["start_new_session"] = True
    with LOG.open("ab") as log:
        process = subprocess.Popen(
            # -u: sin búfer, o el aviso "No browser registered" no llega al log a tiempo y un
            # modelo descartado se da por enviado.
            [sys.executable, "-u", str(SERVER), "--host", HOST, "--port", str(PORT)],
            stdout=log,
            stderr=subprocess.STDOUT,
            stdin=subprocess.DEVNULL,
            cwd=ROOT,
            **kwargs,
        )
    PID.write_text(str(process.pid), encoding="utf-8")
    return process.pid


def wait_for_server(timeout: float = START_TIMEOUT) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if viewer_up():
            return True
        time.sleep(0.2)
    return False


def log_size() -> int | None:
    """Tamaño del log del visor, o None si el servidor no lo escribe (es ajeno)."""
    try:
        return LOG.stat().st_size
    except OSError:
        return None


def dropped_after(mark: int) -> bool:
    """¿El servidor ha descartado algún modelo desde el byte `mark`?"""
    deadline = time.monotonic() + SEND_TIMEOUT
    while True:
        try:
            discarded = DROPPED.encode() in LOG.read_bytes()[mark:]
        except OSError:
            discarded = False
        if discarded or time.monotonic() >= deadline:
            return discarded
        time.sleep(0.1)


def wait_for_page(mark: int, timeout: float = PAGE_TIMEOUT) -> bool:
    """Espera a que una página se registre en el servidor después del byte `mark` del log.

    El servidor manda cada modelo a la última página registrada. Si se envía antes de que la
    pestaña nueva se registre, lo recibe una pestaña vieja y la nueva se queda con el logo.
    """
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            if REGISTERED.encode() in LOG.read_bytes()[mark:]:
                return True
        except OSError:
            pass
        time.sleep(0.2)
    return False


def rendered() -> bool:
    """¿El navegador ya ha dibujado algo (su estado deja de estar vacío)?"""
    deadline = time.monotonic() + RENDER_TIMEOUT
    while time.monotonic() < deadline:
        if status(port=PORT):
            return True
        time.sleep(0.2)
    return False


def push_part(scene: Scene, watching: bool, was_empty: bool) -> bool:
    """Envía la pieza al visor hasta que algo confirma que hay un navegador detrás.

    `watching` es True cuando el log del servidor es nuestro: entonces se ve si el
    modelo se ha descartado. Si el servidor es ajeno (p. ej. el de preview_start)
    lo único comprobable es que el visor pase de no tener estado a tenerlo; si ya
    lo tenía, se da por enviado.
    """
    for attempt in range(ATTEMPTS):
        if attempt == 0 and not watching:
            time.sleep(GRACE)
        mark = log_size()
        # progress="" apaga la barra de progreso de la teselación en la terminal.
        show(
            *scene.objects,
            port=PORT,
            names=scene.names,
            colors=scene.colors,
            alphas=scene.alphas,
            explode=True if scene.explode else None,
            progress="",
        )

        if watching:
            delivered = not dropped_after(mark)
        elif was_empty:
            delivered = rendered()
        else:
            delivered = True

        if delivered:
            return True
        print("El visor todavía no tiene la página con la pieza; espero ...")
        time.sleep(RETRY_DELAY)
    return False


def command_line(pid: int) -> str:
    """Línea de comandos del proceso `pid`, o "" si no existe o no se puede leer."""
    if sys.platform == "win32":
        query = f"(Get-CimInstance Win32_Process -Filter 'ProcessId={pid}').CommandLine"
        cmd = ["powershell", "-NoProfile", "-NonInteractive", "-Command", query]
    else:
        cmd = ["ps", "-p", str(pid), "-o", "args="]
    try:
        done = subprocess.run(cmd, capture_output=True, text=True, timeout=PROBE_TIMEOUT)
    except (OSError, subprocess.SubprocessError):
        return ""
    return done.stdout.strip()


def stop_viewer() -> None:
    """Para el visor que arrancó este script (el de preview_start se para en la vista previa)."""
    try:
        pid = int(PID.read_text(encoding="utf-8").strip())
    except (OSError, ValueError):
        pid = None
    if pid is None:
        print("No hay visor arrancado por este script.")
        return
    PID.unlink(missing_ok=True)
    # El pid se guardó al arrancar: si el visor murió, el sistema pudo dárselo a otro
    # proceso. Solo se termina si sigue siendo el visor.
    if SERVER.name not in command_line(pid):
        print("No hay visor arrancado por este script.")
        return
    try:
        os.kill(pid, signal.SIGTERM)  # en Windows termina el proceso
    except OSError:
        print(f"El visor (pid {pid}) ya no estaba corriendo.")
        return
    print(f"Visor detenido (pid {pid}).")


def deliver(scene: Scene, open_page: bool) -> bool:
    """Abre la página (si se pide) y envía la pieza cuando hay una página que la reciba."""
    watching = log_size() is not None
    was_empty = not status(port=PORT)
    mark = log_size() or 0

    if open_page:
        if not webbrowser.open(URL):
            print(f"No he podido abrir el navegador; abre {URL} a mano.")
        elif watching and not wait_for_page(mark):
            print("La pestaña nueva tarda en cargar; envío la pieza igualmente.")

    return push_part(scene, watching, was_empty)


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("piece", nargs="?", help="carpeta de projects/, p. ej. lotus11-rear-wheel")
    parser.add_argument("--script", help="script de la pieza si la carpeta tiene más de uno")
    parser.add_argument(
        "--no-open", action="store_true", help="no abrir el navegador (la página ya está abierta)"
    )
    parser.add_argument(
        "--explode",
        action="store_true",
        help="abrir el visor con la vista explosionada (si la pieza tiene varios bloques)",
    )
    parser.add_argument(
        "--stop", action="store_true", help="parar el visor que arrancó este script"
    )
    args = parser.parse_args()

    if args.stop:
        stop_viewer()
        return
    if not args.piece:
        parser.error("falta la pieza, p. ej. lotus11-rear-wheel (o usa --stop)")

    scene = make_scene(args.piece, args.script, args.explode)

    if not viewer_up():
        print("Arrancando el visor ...")
        start_viewer()
        if not wait_for_server():
            raise SystemExit(
                f"El visor no ha arrancado en {URL}; la salida está en {LOG.relative_to(ROOT)}"
            )

    if not deliver(scene, open_page=not args.no_open):
        raise SystemExit(
            f"No hay ninguna página del visor en {URL}. "
            "Ábrela (o quita --no-open) y vuelve a ejecutar el comando."
        )

    print(f"Enviado: {args.piece}")
    print(f"Visor: {URL}")


if __name__ == "__main__":
    main()
