"""Muestra de encaje de la lámpara: un trozo corto de cada lado de la junta a presión.

Se imprime antes que la lámpara entera para comprobar con la impresora real que el tubo
entra en el bloque opaco con la holgura prevista (CLEARANCE_PRESS). La geometría es la de la
lámpara: usa prism(), ring() y tube_seat() de su part.py, así que lo que se mide aquí es lo que se
imprimirá allí, con la planta completa (el alabeo de un anillo de 110 mm de lado es parte de lo
que se prueba).

Ejecutar desde la raíz del repo:
    python projects\\lamp-fit-sample\\part.py

Deja en exports/ un STEP y un STL por trozo (para imprimir) y uno del conjunto encajado.
"""

import sys
from pathlib import Path

# Permite importar common/ al ejecutar el script directamente.
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from build123d import Compound, Pos

from common.export import export_all
from common.parts import load_module

# La lámpara de la que se copia la junta: planta, pared, falda y holgura salen de ahí.
lamp = load_module("lamp-truncated-triangle")

# --- Parámetros de diseño (mm) ---
# Solo las alturas son propias de la muestra; el resto es de la lámpara y no se repite aquí.
# Las dos superan JOINT_DEPTH (8) y dejan sitio al asiento.
PLUG_HEIGHT = 15.0  # mm, trozo de tubo
SOCKET_HEIGHT = 15.0  # mm, borde del bloque opaco que recibe el tubo

NAME = "lamp-fit-sample"  # nombre base de los archivos exportados

# Cómo se ve cada trozo en el visor: el que entra es el tubo central, PLA translúcido.
VIEW_COLORS = {"plug": "#ffd166", "socket": "#a9b1b8"}
VIEW_ALPHAS = {"plug": 0.45, "socket": 1.0}


def build_plug():
    """El extremo del tubo central: un anillo liso."""
    return lamp.ring(lamp.tube_inset(), lamp.tube_inset() + lamp.WALL, 0, PLUG_HEIGHT)


def build_socket():
    """El borde de arriba del bloque inferior: pared, falda y asiento del tubo."""
    seat = SOCKET_HEIGHT - lamp.JOINT_DEPTH
    block = lamp.ring(0, lamp.WALL, 0, SOCKET_HEIGHT)
    block -= lamp.prism(lamp.SKIRT, seat, SOCKET_HEIGHT + 1)
    return block + lamp.tube_seat(seat)


def blocks():
    """Los dos trozos tal como se imprimen: apoyados en z = 0."""
    return {"plug": build_plug(), "socket": build_socket()}


def assembly():
    """Los dos trozos encajados: el tubo dentro de la falda, apoyado en el asiento."""
    parts = blocks()
    seat = SOCKET_HEIGHT - lamp.JOINT_DEPTH
    return {"plug": Pos(0, 0, seat) * parts["plug"], "socket": parts["socket"]}


def build():
    """Devuelve el conjunto encajado sin exportar; los tests lo llaman directamente."""
    return Compound(list(assembly().values()))


if __name__ == "__main__":
    for key, block in blocks().items():
        export_all(block, __file__, f"{NAME}-{key}")
    export_all(build(), __file__, f"{NAME}-assembled")
