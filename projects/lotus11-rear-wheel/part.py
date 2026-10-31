"""Rueda trasera del Lotus 11 (CyberBrick) rehecha para otra junta tórica y otro eje.

Parte de rear_left_wheel.stl de MakerWorld (modelo 2448823, no se copia al repo): la rueda es de
revolución, así que se reconstruye su perfil en vez de editar la malla. Dos cambios sobre el
original, ambos de la especificación (README.md):
  - las tres gargantas se agrandan para la junta N19 24,6 x 3,6 (original: fondo Ø23, arco de 3 mm);
  - el agujero del eje, trilobulado, se cierra para que agarre un eje de 1,4 mm.
Izquierda y derecha son la misma pieza (el perfil y los tres lóbulos son simétricos).

Ejecutar desde la raíz del repo:
    python projects\\lotus11-rear-wheel\\part.py
"""

import math
import sys
from pathlib import Path

# Permite importar common/ al ejecutar el script directamente.
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from build123d import (
    Axis,
    BuildLine,
    BuildPart,
    BuildSketch,
    Cylinder,
    Line,
    Plane,
    Polygon,
    Pos,
    Rot,
    ThreePointArc,
    extrude,
    make_face,
    revolve,
)

from common.export import export_all

# --- Parámetros de diseño (mm) ---
# Junta tórica (la que se tiene, N19)
RING_ID = 24.6  # mm, diámetro interior de la junta: fondo de la garganta
RING_SECTION = 3.6  # mm, sección de la junta
RING_SQUEEZE = 0.2  # mm, por lado: garganta más estrecha que la junta (el original aprieta igual)

# Gargantas y rebordes (perfil sacado del STL original; original: fondo Ø23, arco r=1,5)
WIDTH = 15.5  # mm, ancho total (eje Z); no cambia, lo fija el chasis
GROOVE_PITCH = 5.45  # mm, entre garganta central y cada exterior (original: 5,55)
GROOVE_DEPTH = 1.0  # mm, del fondo al borde de la garganta
RIDGE_DIAMETER = 28.8  # mm, reborde entre gargantas (original: 27)
EDGE_CHAMFER = 0.3  # mm, chaflán de los rebordes y de las caras de los extremos

# Interior de revolución (copiado del original)
FRONT_POCKET_DIAMETER = 18.0  # mm, cavidad cónica por la cara z=0
FRONT_POCKET_WALL_HEIGHT = 2.77  # mm, donde acaba la pared recta y empieza el cono
FRONT_POCKET_CHAMFER = 0.5  # mm, entrada de la cavidad (9,5 -> 9,0)
BORE_BOTTOM_Z = 7.38  # mm, donde el cono llega al agujero del eje
BORE_TOP_Z = 11.4  # mm, suelo de la cavidad trasera (agujero de 4 mm de largo)
REAR_POCKET_DIAMETER = 16.0  # mm, cavidad por la cara z=15.5
REAR_POCKET_CHAMFER = 1.0  # mm, entrada de esa cavidad
BOSS_INNER_DIAMETER = 6.0  # mm, anillo central de la cavidad trasera
BOSS_OUTER_DIAMETER = 10.0  # mm
BOSS_TOP_Z = 13.4  # mm, altura del anillo

# Agujero del eje: círculo de alivio y tres lóbulos que agarran
BORE_RELIEF_DIAMETER = 2.0  # mm, círculo de alivio (como el original)
AXLE_DIAMETER = 1.4  # mm, medido con calibre
LOBE_COUNT = 3  # lóbulos que agarran el eje
LOBE_ANGLE = 60.0  # grados, ancho angular de cada lóbulo
LOBE_FIRST_ANGLE = 90.0  # grados, dirección del primer lóbulo (como el original)
LOBE_SHRINK = 0.1  # mm, lo que la impresora cierra el agujero (original Ø1,7 -> impreso ~1,6)
LOBE_INTERFERENCE = 0.1  # mm, por lado: cuánto más estrecho que el eje queda el agujero impreso

NAME = "lotus11-rear-wheel"  # nombre base de los archivos exportados

# --- Derivados ---
GROOVE_BOTTOM_R = RING_ID / 2  # mm, la junta asienta sin estirarse
GROOVE_LIP_R = GROOVE_BOTTOM_R + GROOVE_DEPTH  # mm
GROOVE_HALF_WIDTH = RING_SECTION / 2 - RING_SQUEEZE  # mm, en el borde de la garganta
RIDGE_R = RIDGE_DIAMETER / 2  # mm
LOBE_DIAMETER = AXLE_DIAMETER - 2 * LOBE_INTERFERENCE + LOBE_SHRINK  # mm, el que se modela
GROOVE_CENTERS = (WIDTH / 2 - GROOVE_PITCH, WIDTH / 2, WIDTH / 2 + GROOVE_PITCH)  # mm, en z


def profile_path():
    """Contorno (r, z) de la sección con el agujero de alivio ya hecho: punto de inicio y segmentos.

    Cada segmento es ("line", fin) o ("arc", medio, fin).
    """
    c = EDGE_CHAMFER
    relief = BORE_RELIEF_DIAMETER / 2
    start = (relief, BORE_TOP_Z)
    segments = [
        ("line", (BOSS_INNER_DIAMETER / 2, BORE_TOP_Z)),
        ("line", (BOSS_INNER_DIAMETER / 2, BOSS_TOP_Z)),
        ("line", (BOSS_OUTER_DIAMETER / 2, BOSS_TOP_Z)),
        ("line", (BOSS_OUTER_DIAMETER / 2, BORE_TOP_Z)),
        ("line", (REAR_POCKET_DIAMETER / 2, BORE_TOP_Z)),
        ("line", (REAR_POCKET_DIAMETER / 2, WIDTH - REAR_POCKET_CHAMFER)),
        ("line", (REAR_POCKET_DIAMETER / 2 + REAR_POCKET_CHAMFER, WIDTH)),
        # cara trasera y flanco exterior, de arriba abajo
        ("line", (GROOVE_LIP_R - c, WIDTH)),
        ("line", (GROOVE_LIP_R, WIDTH - c)),
    ]
    centers = GROOVE_CENTERS[::-1]  # de z alto a z bajo
    for i, zc in enumerate(centers):
        top, bottom = zc + GROOVE_HALF_WIDTH, zc - GROOVE_HALF_WIDTH
        if i == 0:  # en las demás, el reborde anterior ya termina en el borde de la garganta
            segments.append(("line", (GROOVE_LIP_R, top)))
        segments.append(("arc", (GROOVE_BOTTOM_R, zc), (GROOVE_LIP_R, bottom)))
        if i < len(centers) - 1:
            next_top = centers[i + 1] + GROOVE_HALF_WIDTH
            segments += [
                ("line", (RIDGE_R - c, bottom)),
                ("line", (RIDGE_R, bottom - c)),
                ("line", (RIDGE_R, next_top + c)),
                ("line", (RIDGE_R - c, next_top)),
                ("line", (GROOVE_LIP_R, next_top)),
            ]
    segments += [
        ("line", (GROOVE_LIP_R, c)),
        ("line", (GROOVE_LIP_R - c, 0.0)),
        ("line", (FRONT_POCKET_DIAMETER / 2 + FRONT_POCKET_CHAMFER, 0.0)),
        ("line", (FRONT_POCKET_DIAMETER / 2, FRONT_POCKET_CHAMFER)),
        ("line", (FRONT_POCKET_DIAMETER / 2, FRONT_POCKET_WALL_HEIGHT)),
        ("line", (relief, BORE_BOTTOM_Z)),
    ]
    return start, segments


def build():
    """Devuelve el sólido sin exportar; los tests lo llaman directamente."""
    start, segments = profile_path()
    with BuildPart() as wheel:
        with BuildSketch(Plane.XZ):
            with BuildLine():
                current = start
                for kind, *points in segments:
                    if kind == "line":
                        Line(current, points[0])
                    else:
                        ThreePointArc(current, points[0], points[1])
                    current = points[-1]
                Line(current, start)
            make_face()
        revolve(axis=Axis.Z)

    # Lóbulos: anillo entre el radio del lóbulo y el de alivio, recortado a tres sectores.
    height = BORE_TOP_Z - BORE_BOTTOM_Z
    relief = BORE_RELIEF_DIAMETER / 2
    ring = Cylinder(relief + 0.1, height) - Cylinder(LOBE_DIAMETER / 2, height)
    reach = 3 * relief
    half = math.radians(LOBE_ANGLE / 2)
    with BuildPart() as sector:
        with BuildSketch():
            Polygon(
                (0, 0),
                (reach * math.cos(half), -reach * math.sin(half)),
                (reach * math.cos(half), reach * math.sin(half)),
                align=None,
            )
        extrude(amount=height / 2, both=True)
    lobes = None
    for i in range(LOBE_COUNT):
        angle = LOBE_FIRST_ANGLE + i * 360 / LOBE_COUNT
        part = (Rot(Z=angle) * sector.part) & ring
        lobes = part if lobes is None else lobes + part
    return wheel.part + Pos(0, 0, (BORE_TOP_Z + BORE_BOTTOM_Z) / 2) * lobes


if __name__ == "__main__":
    export_all(build(), __file__, NAME)
