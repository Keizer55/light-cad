"""Lámpara de triángulo truncado en tres bloques (inferior, central y superior) y placa suelta.

Ejecutar desde la raíz del repo:
    python projects\\lamp-truncated-triangle\\part.py

Deja en exports/ un STEP y un STL por pieza (para imprimir) y uno del conjunto montado.
"""

import math
import sys
from pathlib import Path

# Permite importar light_cad/ al ejecutar el script directamente.
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from build123d import Box, Compound, Cylinder, Plane, Polygon, Pos, Rotation, extrude, loft, mirror

from light_cad.export import export_all
from light_cad.tolerances import CLEARANCE_LOOSE, CLEARANCE_PRESS, MIN_WALL, hole_diameter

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
PLATE = 4.0  # mm, grosor de la placa suelta (rosca libre ≈ 15)
PLATE_TOP = PLATE + NUT_LENGTH + CABLE_DROP  # mm, cara de arriba de la placa
TOP_HEIGHT = 50.0  # mm, bloque superior (tapa con ranuras); el inferior mide lo mismo
BOTTOM_HEIGHT = TOP_HEIGHT  # mm, bloque inferior (carcasa de la placa)
SOCKET_SINK = BOTTOM_HEIGHT - PLATE_TOP  # mm, cuánto del casquillo queda dentro del inferior
MIDDLE_HEIGHT = SOCKET_LENGTH - SOCKET_SINK + BULB_OUT + AIR_ABOVE_BULB  # mm, central a la vista

WALL = 2.0  # mm, pared de los bloques opacos (inferior y superior)
MIDDLE_WALL = 1.2  # mm, pared del tubo translúcido (3 perímetros de 0.4: deja pasar más luz)
ROOF = 3.0  # mm, techo del bloque superior

# Casquillo E27: su rosca fina atraviesa la placa y la tuerca moleteada aprieta desde abajo.
SOCKET_THREAD = 10.0  # mm, diámetro de la rosca del casquillo (agujero a hole_diameter)

# Salida del cable: una muesca en el borde inferior de la cara del frente, y en la placa una ranura
# desde su canto hasta el agujero. El enchufe no cabe por el agujero: se pasa por dentro de la
# carcasa antes de bajar la placa, y el cable se mete en la muesca desde abajo.
CABLE_SLOT_WIDTH = 8.0  # mm, ancho de la muesca y de la ranura (cable + holgura, sin medir)
CABLE_SLOT_HEIGHT = 12.0  # mm, alto de la muesca, desde el borde inferior

# Apoyo de la placa: un reborde interior con la cara de abajo a 45° para imprimir sin soportes.
LEDGE_WIDTH = 5.0  # mm, cuánto sale de la pared el apoyo de la placa
LEDGE_FLAT = 1.0  # mm, canto vertical de los apoyos (placa y tubo)

# Unión a presión: el bloque central es un tubo liso, metido SKIRT + holgura respecto a la planta,
# que entra JOINT_DEPTH en el inferior y en el superior. Allí lo tapa una falda opaca por fuera y
# apoya en un asiento: detrás de la parte translúcida visible no queda nada.
SKIRT = MIN_WALL  # mm, grosor de la falda que abraza el tubo
JOINT_DEPTH = 8.0  # mm, cuánto entra el tubo en cada bloque opaco

# Ranuras de ventilación del bloque superior (verticales, en las tres caras largas).
SLOT_WIDTH = 3.0  # mm, ancho de cada ranura
SLOT_LENGTH = 30.0  # mm, largo (vertical) de cada ranura
SLOT_BOTTOM = 14.0  # mm, altura del extremo inferior de la ranura sobre el borde del bloque
SLOTS_PER_FACE = 5  # ranuras por cada cara larga
SLOT_PITCH = 12.0  # mm, distancia entre ranuras de una misma cara

NAME = "lamp-truncated-triangle"  # nombre base de los archivos exportados

# Cómo se ve cada bloque en el visor (scripts/view.py): el central es el de PLA translúcido.
VIEW_COLORS = {"bottom": "#a9b1b8", "plate": "#6c757d", "middle": "#ffd166", "top": "#a9b1b8"}
VIEW_ALPHAS = {"bottom": 1.0, "plate": 1.0, "middle": 0.45, "top": 1.0}

# Orientación de impresión (README, «Printing»): el bloque superior se imprime boca abajo, con
# el techo en la cama y la falda hacia arriba; las demás piezas, como se modelan. Grados (x, y, z)
# que light_cad/plate.py aplica antes de apoyar el bloque en la cama.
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


def tube_inset() -> float:
    """Cuánto queda la cara exterior del tubo central dentro de la planta."""
    return SKIRT + CLEARANCE_PRESS


def ledge(top: float, width: float):
    """Apoyo interior que sale `width` de la pared, plano arriba y a 45° por debajo."""
    flat = top - LEDGE_FLAT
    start = flat - width  # a 45°: sube lo mismo que sale
    opening = WALL + width
    chamfer = loft(
        [Pos(0, 0, start) * outline(WALL).face(), Pos(0, 0, flat) * outline(opening).face()]
    )
    # El cuerpo empieza a media pared, para fundirse con ella, y 1 mm antes que el chaflán, para
    # que ningún corte quede enrasado con una cara.
    body = prism(WALL / 2, start - 1, top)
    return body - prism(WALL, start - 2, start) - chamfer - prism(opening, flat, top + 1)


def tube_seat(z: float):
    """Asiento donde apoya el extremo del tubo, bajo la altura z: cubre todo su grosor."""
    # La abertura del apoyo queda en la cara interior del tubo: WALL + ancho = inset + MIDDLE_WALL.
    return ledge(z, tube_inset() + MIDDLE_WALL - WALL)


def face_normal_offset() -> float:
    """Distancia del centro de la planta a cada cara larga (radio del círculo inscrito)."""
    return (LONG_SIDE + 2 * CORNER_CUT) / (2 * math.sqrt(3))


def build_bottom():
    """Carcasa abierta, con el apoyo de la placa, el encaje del tubo y la muesca del cable."""
    seat = BOTTOM_HEIGHT - JOINT_DEPTH
    block = prism(0, 0, BOTTOM_HEIGHT) - prism(WALL, -1, BOTTOM_HEIGHT + 1)
    block -= prism(SKIRT, seat, BOTTOM_HEIGHT + 1)  # deja la falda
    block += tube_seat(seat)
    block += ledge(PLATE_TOP - PLATE, LEDGE_WIDTH)
    notch = Box(CABLE_SLOT_WIDTH, WALL * 4, CABLE_SLOT_HEIGHT + 1)
    block -= Pos(0, -face_normal_offset(), (CABLE_SLOT_HEIGHT - 1) / 2) * notch
    return block


def plate_inset() -> float:
    """Cuánto queda el canto de la placa dentro de la planta: pasa holgada por el asiento."""
    return tube_inset() + MIDDLE_WALL + CLEARANCE_LOOSE


def build_plate():
    """Placa suelta del casquillo, con la ranura del cable desde el canto del frente."""
    plate = prism(plate_inset(), 0, PLATE)
    plate -= Cylinder(radius=hole_diameter(SOCKET_THREAD) / 2, height=PLATE * 3)
    reach = face_normal_offset()
    slit = Box(CABLE_SLOT_WIDTH, reach, PLATE * 3)
    return plate - Pos(0, -reach / 2, 0) * slit


def build_middle():
    """Tubo liso abierto por los dos extremos: lo que se ve más lo que entra en cada vecino."""
    length = MIDDLE_HEIGHT + 2 * JOINT_DEPTH
    return ring(tube_inset(), tube_inset() + MIDDLE_WALL, 0, length)


def build_top():
    """Tapa abierta por abajo, con el encaje del tubo y ranuras de ventilación."""
    height = TOP_HEIGHT
    block = prism(0, 0, height) - prism(WALL, -1, height - ROOF)
    block -= prism(SKIRT, -1, JOINT_DEPTH)  # deja la falda
    # El asiento de la tapa es el de abajo del revés: el tubo apoya desde abajo.
    block += mirror(tube_seat(JOINT_DEPTH), about=Plane.XY.offset(JOINT_DEPTH))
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
    """Las cuatro piezas, apoyadas en z = 0 y sin girar."""
    return {
        "bottom": build_bottom(),
        "plate": build_plate(),
        "middle": build_middle(),
        "top": build_top(),
    }


def assembly():
    """Las piezas por separado, cada una en su posición de montaje."""
    parts = blocks()
    return {
        "bottom": parts["bottom"],
        "plate": Pos(0, 0, PLATE_TOP - PLATE) * parts["plate"],
        "middle": Pos(0, 0, BOTTOM_HEIGHT - JOINT_DEPTH) * parts["middle"],
        "top": Pos(0, 0, BOTTOM_HEIGHT + MIDDLE_HEIGHT) * parts["top"],
    }


def build():
    """Devuelve el conjunto montado sin exportar; los tests lo llaman directamente."""
    return Compound(list(assembly().values()))


if __name__ == "__main__":
    for key, block in blocks().items():
        export_all(block, __file__, f"{NAME}-{key}")
    export_all(build(), __file__, f"{NAME}-assembled")
