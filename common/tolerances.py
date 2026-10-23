"""Tolerancias de impresión 3D (FDM). Todas las medidas en milímetros.

Valores de partida para una impresora FDM típica con boquilla de 0.4 mm y
PLA/PETG. Cada impresora es distinta: imprime una pieza de calibración y
ajusta estos valores si los encajes salen demasiado justos o sueltos.
"""

# --- Impresora ---
NOZZLE_DIAMETER = 0.4  # mm, diámetro de la boquilla
LAYER_HEIGHT = 0.2  # mm, altura de capa habitual

# --- Holguras entre piezas (por lado, es decir, a cada lado del contacto) ---
CLEARANCE_PRESS = 0.1  # mm, ajuste a presión: entra con fuerza y no se suelta
CLEARANCE_SLIDE = 0.2  # mm, ajuste deslizante: entra a mano y se mueve con algo de roce
CLEARANCE_LOOSE = 0.4  # mm, ajuste libre: piezas que giran o se mueven sin esfuerzo

# --- Agujeros ---
# Los agujeros verticales salen más pequeños de lo diseñado (el filamento
# se "come" el borde), así que se suma este valor al diámetro nominal.
HOLE_OVERSIZE = 0.3  # mm, a sumar al diámetro

# Diámetros de paso para tornillos métricos (ISO 273, ajuste medio) más
# HOLE_OVERSIZE ya incluido para compensar la impresión.
SCREW_CLEARANCE_HOLE = {
    "M2": 2.4 + HOLE_OVERSIZE,  # mm
    "M2.5": 2.9 + HOLE_OVERSIZE,  # mm
    "M3": 3.4 + HOLE_OVERSIZE,  # mm
    "M4": 4.5 + HOLE_OVERSIZE,  # mm
    "M5": 5.5 + HOLE_OVERSIZE,  # mm
}

# --- Geometría mínima recomendable ---
MIN_WALL = 3 * NOZZLE_DIAMETER  # mm (1.2), pared con 3 perímetros
MIN_FEATURE = 2 * NOZZLE_DIAMETER  # mm (0.8), detalle más fino que se imprime bien
MIN_FLOOR = 4 * LAYER_HEIGHT  # mm (0.8), suelo/techo con 4 capas


def hole_diameter(nominal: float, oversize: float = HOLE_OVERSIZE) -> float:
    """Diámetro a modelar para que un agujero impreso mida `nominal` mm."""
    return nominal + oversize
