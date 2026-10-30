"""Muestra de encaje de la lámpara: un trozo corto de cada lado de la junta a presión.

Se imprime antes que la lámpara entera para comprobar con la impresora real que el reborde
entra en el bloque vecino con la holgura prevista (CLEARANCE_PRESS). La geometría es la de la
lámpara: usa outline(), ring() y lip() de su part.py, así que lo que se mide aquí es lo que se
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

# La lámpara de la que se copia la junta: planta, pared, reborde y holgura salen de ahí.
lamp = load_module("lamp-truncated-triangle")

# --- Parámetros de diseño (mm) ---
# Solo las alturas son propias de la muestra; el resto es de la lámpara y no se repite aquí.
# Las dos superan LIP_ANCHOR y LIP_HEIGHT (8): el reborde se funde entero y entra entero.
PLUG_HEIGHT = 15.0  # mm, pared del trozo con reborde, sin contar el reborde
SOCKET_HEIGHT = 15.0  # mm, pared del trozo que recibe el reborde

NAME = "lamp-fit-sample"  # nombre base de los archivos exportados

# Cómo se ve cada trozo en el visor: el que recibe es el del bloque central, PLA translúcido.
VIEW_COLORS = {"plug": "#a9b1b8", "socket": "#ffd166"}
VIEW_ALPHAS = {"plug": 1.0, "socket": 0.45}


def build_plug():
    """El borde de arriba del bloque inferior: anillo de pared con el reborde hacia arriba."""
    return lamp.ring(0, lamp.WALL, 0, PLUG_HEIGHT) + lamp.lip(PLUG_HEIGHT, +1)


def build_socket():
    """El borde de abajo del bloque central: un anillo liso donde entra el reborde."""
    return lamp.ring(0, lamp.WALL, 0, SOCKET_HEIGHT)


def blocks():
    """Los dos trozos tal como se imprimen: apoyados en z = 0, reborde hacia arriba."""
    return {"plug": build_plug(), "socket": build_socket()}


def assembly():
    """Los dos trozos encajados: el anillo liso sobre el reborde, como en la lámpara."""
    parts = blocks()
    return {"plug": parts["plug"], "socket": Pos(0, 0, PLUG_HEIGHT) * parts["socket"]}


def build():
    """Devuelve el conjunto encajado sin exportar; los tests lo llaman directamente."""
    return Compound(list(assembly().values()))


if __name__ == "__main__":
    for key, block in blocks().items():
        export_all(block, __file__, f"{NAME}-{key}")
    export_all(build(), __file__, f"{NAME}-assembled")
