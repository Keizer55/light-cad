"""Galga de agujeros: agujeros verticales y horizontales de 2 a 10 mm, cada uno rotulado.

Harness del probe fit-calibration (docs/probes/fit-calibration.md). Una placa con una fila de
agujeros verticales (eje Z) y, detrás, un muro con la misma fila de agujeros horizontales
(eje Y). Cada columna lleva el mismo diámetro nominal, rotulado en relieve entre las dos filas.
Los agujeros se modelan al diámetro nominal, sin HOLE_OVERSIZE: lo que se mide es cuánto los
cierra la impresora.

Ejecutar desde la raíz del repo:
    python projects\\calibration-holes\\holes.py
"""

import sys
from pathlib import Path

# Permite importar light_cad/ al ejecutar el script directamente.
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from build123d import Align, Box, Cylinder, Pos, Rot

from light_cad.export import export_all
from light_cad.label import raised_text

# --- Parámetros de diseño (mm) ---
FIRST_DIAMETER = 2.0  # mm, agujero más pequeño
LAST_DIAMETER = 10.0  # mm, agujero más grande
DIAMETER_STEP = 1.0  # mm, salto entre agujeros vecinos
BASE_THICKNESS = 4.0  # mm, grosor de la placa: el largo de los agujeros verticales
WALL_THICKNESS = 4.0  # mm, grosor del muro: el largo de los agujeros horizontales
HOLE_GAP = 3.0  # mm, material entre los bordes de dos agujeros vecinos
EDGE_MARGIN = 3.0  # mm, de los bordes de la placa a los agujeros más externos
MARK_WIDTH = 7.0  # mm, columna a la izquierda para las marcas V y H
WALL_TOP_MARGIN = 2.0  # mm, material sobre el agujero más grande, hasta lo alto del muro
BELOW_HOLE = 1.0  # mm, material entre la placa y la parte baja del agujero más grande
LABEL_SIZE = 4.5  # mm, altura de la fuente de los rótulos (mayúsculas ≈ 3.3)
LABEL_HEIGHT = 0.6  # mm, relieve de los rótulos (3 capas de 0.2)
LABEL_CLEARANCE = 1.5  # mm, aire entre el rótulo y los agujeros o el muro

NAME = "calibration-holes"  # nombre base de los archivos exportados

# --- Derivados ---
HOLE_COUNT = round((LAST_DIAMETER - FIRST_DIAMETER) / DIAMETER_STEP) + 1
DIAMETERS = tuple(round(FIRST_DIAMETER + i * DIAMETER_STEP, 3) for i in range(HOLE_COUNT))
VERTICAL_Y = EDGE_MARGIN + LAST_DIAMETER / 2  # mm, eje Y de la fila de agujeros verticales
LABEL_Y = VERTICAL_Y + LAST_DIAMETER / 2 + LABEL_CLEARANCE + LABEL_SIZE / 2  # mm, fila de rótulos
WALL_Y0 = LABEL_Y + LABEL_SIZE / 2 + LABEL_CLEARANCE  # mm, cara delantera del muro
HORIZONTAL_Y = WALL_Y0 + WALL_THICKNESS / 2  # mm, plano medio del muro (por donde pasan los ejes Y)
DEPTH = WALL_Y0 + WALL_THICKNESS  # mm, fondo de la placa (eje Y)
HORIZONTAL_Z = BASE_THICKNESS + BELOW_HOLE + LAST_DIAMETER / 2  # mm, altura común de los ejes
WALL_TOP = HORIZONTAL_Z + LAST_DIAMETER / 2 + WALL_TOP_MARGIN  # mm, altura total de la pieza


def _centres() -> tuple[float, ...]:
    x = MARK_WIDTH + EDGE_MARGIN + DIAMETERS[0] / 2
    centres = [x]
    for before, after in zip(DIAMETERS, DIAMETERS[1:], strict=False):
        x += (before + after) / 2 + HOLE_GAP
        centres.append(x)
    return tuple(round(c, 6) for c in centres)


CENTRES = _centres()  # mm, posición X del eje de cada columna
LENGTH = CENTRES[-1] + DIAMETERS[-1] / 2 + EDGE_MARGIN  # mm, largo de la placa (eje X)


def build():
    """Devuelve el sólido sin exportar; los tests lo llaman directamente."""
    corner = (Align.MIN, Align.MIN, Align.MIN)
    part = Box(LENGTH, DEPTH, BASE_THICKNESS, align=corner)
    part += Pos(0, WALL_Y0, 0) * Box(LENGTH, WALL_THICKNESS, WALL_TOP, align=corner)
    for x, diameter in zip(CENTRES, DIAMETERS, strict=True):
        radius = diameter / 2
        part -= Pos(x, VERTICAL_Y, BASE_THICKNESS / 2) * Cylinder(radius, BASE_THICKNESS + 1)
        part -= (
            Pos(x, HORIZONTAL_Y, HORIZONTAL_Z) * Rot(X=90) * Cylinder(radius, WALL_THICKNESS + 1)
        )
        label = f"{diameter:g}"
        part += raised_text(label, LABEL_SIZE, LABEL_HEIGHT, x, LABEL_Y, BASE_THICKNESS)
    # V: fila de agujeros verticales (en la placa); H: fila de horizontales (en el muro).
    mark_x = MARK_WIDTH / 2
    part += raised_text("V", LABEL_SIZE, LABEL_HEIGHT, mark_x, VERTICAL_Y, BASE_THICKNESS)
    part += raised_text("H", LABEL_SIZE, LABEL_HEIGHT, mark_x, HORIZONTAL_Y, WALL_TOP)
    return part


if __name__ == "__main__":
    export_all(build(), __file__, NAME)
