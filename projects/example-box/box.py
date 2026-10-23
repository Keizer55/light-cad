"""Caja de ejemplo con un agujero pasante y chaflán en las aristas.

Ejecutar desde la raíz del repo:
    python projects\\example-box\\box.py
"""

import sys
from pathlib import Path

# Permite importar common/ al ejecutar el script directamente.
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from build123d import Box, Cylinder, chamfer

from common.export import export_all
from common.tolerances import hole_diameter

# --- Parámetros de diseño (mm) ---
LENGTH = 40.0  # mm, largo de la caja (eje X)
WIDTH = 30.0  # mm, ancho de la caja (eje Y)
HEIGHT = 20.0  # mm, alto de la caja (eje Z)
HOLE_NOMINAL = 8.0  # mm, diámetro que debe medir el agujero una vez impreso
CHAMFER = 1.5  # mm, tamaño del chaflán en las aristas exteriores

NAME = "example-box"  # nombre base de los archivos exportados


def build():
    part = Box(LENGTH, WIDTH, HEIGHT)
    part = chamfer(part.edges(), length=CHAMFER)
    part -= Cylinder(radius=hole_diameter(HOLE_NOMINAL) / 2, height=HEIGHT)
    return part


if __name__ == "__main__":
    export_all(build(), __file__, NAME)
