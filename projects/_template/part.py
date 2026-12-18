"""Plantilla de pieza: copiar la carpeta a projects/<pieza>/ y sustituir.

Ejecutar desde la raíz del repo:
    python projects\\<pieza>\\part.py
"""

import sys
from pathlib import Path

# Permite importar light_cad/ al ejecutar el script directamente.
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from build123d import Box

from light_cad.export import export_all

# --- Parámetros de diseño (mm) ---
# Cada medida crítica de la especificación (README.md) tiene aquí su parámetro.
# Opcional: declara límites reales en el comentario, p. ej. [5..40; step 1],
# o en un dict PARAMS literal (también para parámetros booleanos/de texto).
# Sin declarar, los límites aceptados son el defecto /10 a *10.
LENGTH = 20.0  # mm, largo (eje X)
WIDTH = 20.0  # mm, ancho (eje Y)
HEIGHT = 10.0  # mm, alto (eje Z)

NAME = "template"  # nombre base de los archivos exportados


def build():
    """Devuelve el sólido sin exportar; los tests lo llaman directamente."""
    return Box(LENGTH, WIDTH, HEIGHT)


if __name__ == "__main__":
    export_all(build(), __file__, NAME)
