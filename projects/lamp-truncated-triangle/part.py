"""Lámpara de triángulo truncado en tres bloques (inferior, central y superior).

Ejecutar desde la raíz del repo:
    python projects\\lamp-truncated-triangle\\part.py

Deja en exports/ un STEP y un STL por bloque (para imprimir) y uno del conjunto montado.
"""

import math
import sys
from pathlib import Path

# Permite importar common/ al ejecutar el script directamente.
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from build123d import Box, Compound, Cylinder, Polygon, Pos, Rotation, extrude

from common.export import export_all
from common.tolerances import CLEARANCE_PRESS, MIN_WALL, hole_diameter

# --- Parámetros de diseño (mm) ---
# Cada medida crítica de la especificación (README.md) tiene aquí su parámetro.

# Planta: hexágono de lados alternos LONG_SIDE y CORNER_CUT, todos los ángulos de 120°.
LONG_SIDE = 110.0  # mm, lado largo de la planta (los tres lados sin cortar)
CORNER_CUT = 30.0  # mm, lado de cada esquina cortada

# Lo que va dentro, medido con regla (boceto del 2026-10-26, README "Bulb screwed into the socket").
SOCKET_LENGTH = 60.0  # mm, cuerpo del casquillo, de la boca a la cúpula
SOCKET_DIAMETER = 40.0  # mm, cuerpo del casquillo
BULB_OUT = 90.0  # mm, bombilla fuera del casquillo, enroscada
BULB_DIAMETER = 60.0  # mm, ancho del globo de la bombilla
NUT_LENGTH = 20.0  # mm, tuerca moleteada (Ø14)
AIR_ABOVE_BULB = 12.0  # mm, aire entre la punta de la bombilla y la tapa
CABLE_DROP = 14.0  # mm, hueco bajo la tuerca para que el cable gire hacia la ranura

# Alturas de los tres bloques (el conjunto mide la suma). La placa baja hasta lo justo para
# alojar la tuerca y el giro del cable. El bloque inferior mide lo mismo que el superior (por
# proporción); esconde SOCKET_SINK mm del casquillo, y el bloque central, translúcido, abarca lo
# que queda del casquillo y la bombilla.
PLATE = 4.0  # mm, grosor de la placa del bloque inferior (rosca libre ≈ 15)
GATE_ABOVE_PLATE = 8.0  # mm, cuánto sube el corte del cable sobre la placa (cable Ø6 + holgura)
PLATE_TOP = PLATE + NUT_LENGTH + CABLE_DROP  # mm, cara de arriba de la placa
TOP_HEIGHT = 50.0  # mm, bloque superior (tapa con ranuras); el inferior mide lo mismo
BOTTOM_HEIGHT = TOP_HEIGHT  # mm, bloque inferior (carcasa con la placa dentro)
SOCKET_SINK = BOTTOM_HEIGHT - PLATE_TOP  # mm, cuánto del casquillo queda dentro del inferior
MIDDLE_HEIGHT = SOCKET_LENGTH - SOCKET_SINK + BULB_OUT + AIR_ABOVE_BULB  # mm, central translúcido

WALL = 2.0  # mm, pared de los tres bloques
ROOF = 3.0  # mm, techo del bloque superior

# Casquillo E27: su rosca fina atraviesa la placa y la tuerca moleteada aprieta desde abajo.
SOCKET_THREAD = 10.0  # mm, diámetro de la rosca del casquillo (agujero a hole_diameter)

# Entrada del cable: un corte vertical en una cara larga del bloque inferior, del borde de abajo
# hasta GATE_ABOVE_PLATE sobre la placa, que sigue por la placa hasta el agujero. El cable entra de
# lado, antes de bajar el casquillo (el enchufe no cabe por el agujero), y queda en la parte baja.
CABLE_SLOT_WIDTH = 8.0  # mm, ancho del corte (cable + holgura, sin medir)
CABLE_SLOT_HEIGHT = 12.0  # mm, alto donde reposa el cable, desde el borde inferior

# Unión a presión: un reborde de cada bloque entra en el siguiente.
LIP_WALL = MIN_WALL  # mm, grosor del reborde
LIP_HEIGHT = 8.0  # mm, cuánto sobresale el reborde del borde del bloque
LIP_ANCHOR = 8.0  # mm, cuánto se funde el reborde con el bloque al que pertenece

# Ranuras de ventilación del bloque superior (verticales, en las tres caras largas).
SLOT_WIDTH = 3.0  # mm, ancho de cada ranura
SLOT_LENGTH = 30.0  # mm, largo (vertical) de cada ranura
SLOT_BOTTOM = 14.0  # mm, altura del extremo inferior de la ranura sobre el borde del bloque
SLOTS_PER_FACE = 5  # ranuras por cada cara larga
SLOT_PITCH = 12.0  # mm, distancia entre ranuras de una misma cara

NAME = "lamp-truncated-triangle"  # nombre base de los archivos exportados

# Cómo se ve cada bloque en el visor (scripts/view.py): el central es el de PLA translúcido.
VIEW_COLORS = {"bottom": "#a9b1b8", "middle": "#ffd166", "top": "#a9b1b8"}
VIEW_ALPHAS = {"bottom": 1.0, "middle": 0.45, "top": 1.0}

# Orientación de impresión (README, «Printing»): el bloque superior se imprime boca abajo, con
# el techo en la cama y el reborde hacia arriba; los otros dos, como se modelan. Grados (x, y, z)
# que common/plate.py aplica antes de apoyar el bloque en la cama.
PRINT_ROTATIONS = {"top": (180, 0, 0)}

# Al desplazar una pared hacia dentro `d`, cada lado del hexágono de ángulos de 120° se acorta
# 2 d / tan(60°).
_SHRINK = 2 / math.sqrt(3)


def outline(inset: float = 0.0):
    """Planta hexagonal con todos los lados desplazados `inset` mm hacia dentro, centrada."""
    long_side = LONG_SIDE - _SHRINK * inset
    cut = CORNER_CUT - _SHRINK * inset
    points = []
    x = y = 0.0
    for i, length in enumerate([long_side, cut] * 3):
        points.append((x, y))
        angle = math.radians(60 * i)
        x += length * math.cos(angle)
        y += length * math.sin(angle)
    cx = sum(p[0] for p in points) / len(points)
    cy = sum(p[1] for p in points) / len(points)
    return Polygon(*[(px - cx, py - cy) for px, py in points], align=None)


def prism(inset: float, z0: float, z1: float):
    """Prisma de la planta, desplazada `inset` hacia dentro, entre las alturas z0 y z1."""
    return Pos(0, 0, z0) * extrude(outline(inset), amount=z1 - z0)


def ring(inset_out: float, inset_in: float, z0: float, z1: float):
    """Anillo de la planta entre dos desplazamientos, entre las alturas z0 y z1."""
    return prism(inset_out, z0, z1) - prism(inset_in, z0 - 1, z1 + 1)


def lip(z_edge: float, direction: int):
    """Reborde que sobresale del borde z_edge `direction` (+1 hacia arriba, -1 hacia abajo).

    La parte que sobresale queda `CLEARANCE_PRESS` por dentro de la pared, para entrar en el
    bloque vecino; la parte de dentro del bloque llega hasta la pared, y así queda fundida con él.
    """
    inner = WALL + CLEARANCE_PRESS
    protruding = ring(inner, inner + LIP_WALL, *sorted((z_edge, z_edge + direction * LIP_HEIGHT)))
    anchor = ring(WALL, inner + LIP_WALL, *sorted((z_edge, z_edge - direction * LIP_ANCHOR)))
    return protruding + anchor


def face_normal_offset() -> float:
    """Distancia del centro de la planta a cada cara larga (radio del círculo inscrito)."""
    return (LONG_SIDE + 2 * CORNER_CUT) / (2 * math.sqrt(3))


def build_bottom():
    """Carcasa abierta por los dos lados, con la placa del casquillo y la entrada del cable."""
    block = prism(0, 0, BOTTOM_HEIGHT)
    block -= prism(WALL, -1, PLATE_TOP - PLATE)  # hueco de la tuerca, bajo la placa
    block -= prism(WALL, PLATE_TOP, BOTTOM_HEIGHT + 1)  # hueco del casquillo, sobre la placa
    block += lip(BOTTOM_HEIGHT, +1)
    block -= Pos(0, 0, PLATE_TOP - PLATE) * Cylinder(
        radius=hole_diameter(SOCKET_THREAD) / 2, height=PLATE * 3
    )
    reach = face_normal_offset()
    # El corte atraviesa la pared y la placa, del borde exterior al centro del agujero.
    gate_height = PLATE_TOP + GATE_ABOVE_PLATE + 1
    gate = Box(CABLE_SLOT_WIDTH, reach + 1, gate_height)
    block -= Pos(0, -(reach + 1) / 2, gate_height / 2 - 1) * gate
    return block


def build_middle():
    """Tubo abierto por los dos extremos; el reborde de los vecinos entra por dentro."""
    return prism(0, 0, MIDDLE_HEIGHT) - prism(WALL, -1, MIDDLE_HEIGHT + 1)


def build_top():
    """Tapa abierta por abajo con el reborde hacia abajo y ranuras de ventilación."""
    height = TOP_HEIGHT
    block = prism(0, 0, height) - prism(WALL, -1, height - ROOF)
    block += lip(0, -1)
    reach = face_normal_offset()
    slot = Box(SLOT_WIDTH, WALL * 4, SLOT_LENGTH)
    for face in range(3):
        angle = 120 * face
        for i in range(SLOTS_PER_FACE):
            offset = (i - (SLOTS_PER_FACE - 1) / 2) * SLOT_PITCH
            # Cada ranura se coloca en la cara inferior y se gira alrededor del eje de la lámpara.
            placed = Pos(offset, -reach, SLOT_BOTTOM + SLOT_LENGTH / 2) * slot
            block -= Rotation(0, 0, angle) * placed
    return block


def blocks():
    """Los tres bloques tal como se imprimen: apoyados en z = 0, sin girar."""
    return {"bottom": build_bottom(), "middle": build_middle(), "top": build_top()}


def assembly():
    """Los tres bloques por separado, cada uno en su posición de montaje."""
    parts = blocks()
    return {
        "bottom": parts["bottom"],
        "middle": Pos(0, 0, BOTTOM_HEIGHT) * parts["middle"],
        "top": Pos(0, 0, BOTTOM_HEIGHT + MIDDLE_HEIGHT) * parts["top"],
    }


def build():
    """Devuelve el conjunto montado sin exportar; los tests lo llaman directamente."""
    return Compound(list(assembly().values()))


if __name__ == "__main__":
    for key, block in blocks().items():
        export_all(block, __file__, f"{NAME}-{key}")
    export_all(build(), __file__, f"{NAME}-assembled")
