"""Tira de paredes y relieves de 0.4 a 2 mm, cada uno rotulado con su grosor nominal.

Harness del probe fit-calibration (docs/probes/fit-calibration.md). Sobre una base delgada, una
fila de paredes de pie (cada una con su grosor) y delante una fila de nervios en relieve de los
mismos grosores; entre las dos filas, el rótulo de cada columna. Sirve para ver qué grosor
mínimo imprime la impresora como pared y como relieve, y comparar con MIN_WALL y MIN_FEATURE.

Ejecutar desde la raíz del repo:
    python projects\\calibration-walls\\walls.py
"""

import sys
from pathlib import Path

# Permite importar light_cad/ al ejecutar el script directamente.
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from build123d import Align, Box, Pos

from light_cad.export import export_all
from light_cad.label import raised_text

# --- Parámetros de diseño (mm) ---
FIRST_THICKNESS = 0.4  # mm, grosor de la pared y del nervio más finos
LAST_THICKNESS = 2.0  # mm, grosor de la pared y del nervio más gruesos
THICKNESS_STEP = 0.2  # mm, salto entre columnas vecinas
BASE_THICKNESS = 1.2  # mm, grosor de la base (6 capas de 0.2)
WALL_HEIGHT = 6.0  # mm, altura de las paredes sobre la base
WALL_LENGTH = 10.0  # mm, largo de las paredes (eje Y)
RIB_HEIGHT = 0.6  # mm, relieve de los nervios sobre la base (3 capas de 0.2)
RIB_LENGTH = 10.0  # mm, largo de los nervios (eje Y)
PITCH = 9.0  # mm, distancia entre columnas vecinas
EDGE_MARGIN = 3.0  # mm, de los bordes de la base a la primera fila y a los lados
ROW_GAP = 3.0  # mm, entre filas (nervios, rótulos, paredes)
LABEL_SIZE = 4.5  # mm, altura de la fuente de los rótulos (mayúsculas ≈ 3.3)
LABEL_HEIGHT = 0.6  # mm, relieve de los rótulos (3 capas de 0.2)

NAME = "calibration-walls"  # nombre base de los archivos exportados

# --- Derivados ---
COUNT = round((LAST_THICKNESS - FIRST_THICKNESS) / THICKNESS_STEP) + 1
THICKNESSES = tuple(round(FIRST_THICKNESS + i * THICKNESS_STEP, 3) for i in range(COUNT))
LENGTH = 2 * EDGE_MARGIN + COUNT * PITCH  # mm, largo de la base (eje X)
RIB_Y = EDGE_MARGIN + RIB_LENGTH / 2  # mm, eje Y de la fila de nervios
LABEL_Y = EDGE_MARGIN + RIB_LENGTH + ROW_GAP + LABEL_SIZE / 2  # mm, fila de rótulos
WALL_Y0 = LABEL_Y + LABEL_SIZE / 2 + ROW_GAP  # mm, borde delantero de las paredes
WALL_Y = WALL_Y0 + WALL_LENGTH / 2  # mm, eje Y de la fila de paredes
DEPTH = WALL_Y0 + WALL_LENGTH + EDGE_MARGIN  # mm, fondo de la base (eje Y)


def column_x(index: int) -> float:
    """Posición X del centro de la columna `index`."""
    return EDGE_MARGIN + PITCH / 2 + index * PITCH


def build():
    """Devuelve el sólido sin exportar; los tests lo llaman directamente."""
    bottom = (Align.CENTER, Align.CENTER, Align.MIN)
    part = Box(LENGTH, DEPTH, BASE_THICKNESS, align=(Align.MIN,) * 3)
    for i, thickness in enumerate(THICKNESSES):
        x = column_x(i)
        part += Pos(x, WALL_Y, BASE_THICKNESS - 0.1) * Box(
            thickness, WALL_LENGTH, WALL_HEIGHT + 0.1, align=bottom
        )
        part += Pos(x, RIB_Y, BASE_THICKNESS - 0.1) * Box(
            thickness, RIB_LENGTH, RIB_HEIGHT + 0.1, align=bottom
        )
        label = f"{thickness:.1f}"
        part += raised_text(label, LABEL_SIZE, LABEL_HEIGHT, x, LABEL_Y, BASE_THICKNESS)
    return part


if __name__ == "__main__":
    export_all(build(), __file__, NAME)
