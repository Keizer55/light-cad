"""Placa de agujeros de varios diámetros para medir cuánto cierra la impresora un agujero vertical.

Harness del probe fit-calibration (docs/probes/fit-calibration.md). Una fila de agujeros pasantes,
del más pequeño al más grande, en una placa tan gruesa como el agujero del eje de una rueda
(pieza fuera del repo público): se prueba el eje real en cada uno y se anota el último que entra
y el primero que no se mueve.

Ejecutar desde la raíz del repo:
    python projects\\calibration-fit\\fit.py
"""

import sys
from pathlib import Path

# Permite importar light_cad/ al ejecutar el script directamente.
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from build123d import Box, Cylinder, Pos, Rot

from light_cad.export import export_all

# --- Parámetros de diseño (mm) ---
FIRST_DIAMETER = 1.0  # mm, agujero más pequeño (extremo del chaflán de la esquina)
LAST_DIAMETER = 2.0  # mm, agujero más grande
DIAMETER_STEP = 0.1  # mm, salto entre agujeros vecinos
THICKNESS = 4.0  # mm, grosor de la placa: el largo del agujero del eje de la rueda
PITCH = 5.0  # mm, distancia entre centros de agujeros vecinos
WIDTH = 8.0  # mm, ancho de la placa (eje Y)
END_MARGIN = 4.0  # mm, de la placa al centro del primer y último agujero
MARK_CHAMFER = 3.0  # mm, esquina cortada junto al agujero más pequeño

NAME = "calibration-fit"  # nombre base de los archivos exportados

# --- Derivados ---
HOLE_COUNT = round((LAST_DIAMETER - FIRST_DIAMETER) / DIAMETER_STEP) + 1
DIAMETERS = tuple(round(FIRST_DIAMETER + i * DIAMETER_STEP, 3) for i in range(HOLE_COUNT))
LENGTH = 2 * END_MARGIN + (HOLE_COUNT - 1) * PITCH  # mm, largo de la placa (eje X)


def hole_x(index: int) -> float:
    """Posición X del centro del agujero `index`, con la placa centrada en el origen."""
    return -LENGTH / 2 + END_MARGIN + index * PITCH


def build():
    """Devuelve el sólido sin exportar; los tests lo llaman directamente."""
    plate = Box(LENGTH, WIDTH, THICKNESS)
    for i, diameter in enumerate(DIAMETERS):
        plate -= Pos(hole_x(i), 0, 0) * Cylinder(diameter / 2, THICKNESS + 1)
    # Esquina cortada junto al agujero más pequeño: así no se confunde el orden.
    diagonal = MARK_CHAMFER * 2**0.5
    corner = Pos(-LENGTH / 2, -WIDTH / 2, 0) * Rot(Z=45) * Box(diagonal, diagonal, THICKNESS + 1)
    return plate - corner


if __name__ == "__main__":
    export_all(build(), __file__, NAME)
