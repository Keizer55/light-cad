"""Rueda trasera del Lotus 11 (CyberBrick) rehecha para otra junta tórica y otro eje.

Parte de rear_left_wheel.stl de MakerWorld (modelo 2448823, no se copia al repo): la rueda es de
revolución, así que se reconstruye su perfil en vez de editar la malla. Dos cambios sobre el
original, ambos de la especificación (README.md):
  - las tres gargantas se agrandan para la junta N19 24,6 x 3,6 (original: fondo Ø23, arco de 3 mm);
  - el agujero del eje (en el original, trilobulado) pasa a ser un agujero redondo estrecho para
    que agarre un eje de 1,4 mm: los lóbulos de 0,35 mm no los resuelve una boquilla de 0,4.
Izquierda y derecha son la misma pieza (el perfil es de revolución).

Ejecutar desde la raíz del repo:
    python projects\\lotus11-rear-wheel\\part.py
"""

import sys
from pathlib import Path

# Permite importar common/ al ejecutar el script directamente.
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from build123d import (
    Axis,
    BuildLine,
    BuildPart,
    BuildSketch,
    Line,
    Plane,
    ThreePointArc,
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

# Agujero del eje: redondo (los lóbulos del original no se resuelven con boquilla de 0,4)
AXLE_DIAMETER = 1.4  # mm, medido con calibre
BORE_INTERFERENCE = 0.1  # mm, por lado: cuánto más estrecho que el eje queda el agujero impreso
BORE_SHRINK = 0.1  # mm, lo que la impresora cierra el agujero (original Ø1,7 -> impreso ~1,6)

NAME = "lotus11-rear-wheel"  # nombre base de los archivos exportados

# --- Derivados ---
GROOVE_BOTTOM_R = RING_ID / 2  # mm, la junta asienta sin estirarse
GROOVE_LIP_R = GROOVE_BOTTOM_R + GROOVE_DEPTH  # mm
GROOVE_HALF_WIDTH = RING_SECTION / 2 - RING_SQUEEZE  # mm, en el borde de la garganta
RIDGE_R = RIDGE_DIAMETER / 2  # mm
BORE_DIAMETER = AXLE_DIAMETER - 2 * BORE_INTERFERENCE + BORE_SHRINK  # mm, el que se modela
GROOVE_CENTERS = (WIDTH / 2 - GROOVE_PITCH, WIDTH / 2, WIDTH / 2 + GROOVE_PITCH)  # mm, en z


def profile_path():
    """Contorno (r, z) de la sección con el agujero del eje ya hecho: punto de inicio y segmentos.

    Cada segmento es ("line", fin) o ("arc", medio, fin).
    """
    c = EDGE_CHAMFER
    relief = BORE_DIAMETER / 2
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

    return wheel.part


if __name__ == "__main__":
    export_all(build(), __file__, NAME)
