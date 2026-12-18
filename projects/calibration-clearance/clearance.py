"""Probeta de holguras: nueve pines sueltos y una placa con nueve alojamientos.

Harness del probe fit-calibration (docs/probes/fit-calibration.md). Cada pin mide lo mismo; el
alojamiento correspondiente es más ancho en dos veces la holgura de su rótulo (0.10 a 0.50 mm por
lado, en pasos de 0.05). Se prueba cada pin en su alojamiento a mano y se anota qué ajuste da.
Los alojamientos se modelan a pin + 2 x holgura, sin HOLE_OVERSIZE: lo que se mide ya incluye
lo que la impresora cierra el agujero.

La punta de cada pin y el borde de cada alojamiento por el lado de la cama llevan un chaflán
pequeño (LEAD_CHAMFER): las primeras capas se ensanchan (pie de elefante) justo donde el pin
entra y sale, y sin chaflán el ajuste mediría ese ensanchamiento y no la holgura. El chaflán no
toca el tramo de contacto ni la boca superior del alojamiento.

Los pines se imprimen de pie (eje Z, igual que el alojamiento) con la cabeza arriba: el cono
bajo la cabeza evita soportes y la cara plana de la cabeza lleva el rótulo.

Ejecutar desde la raíz del repo:
    python projects\\calibration-clearance\\clearance.py
"""

import sys
from pathlib import Path

# Permite importar light_cad/ al ejecutar el script directamente.
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from build123d import Align, Box, Compound, Cone, Cylinder, Pos

from light_cad.export import export_all
from light_cad.label import raised_text

# --- Parámetros de diseño (mm) ---
FIRST_CLEARANCE = 0.10  # mm, holgura por lado del primer par [0.05..0.30; step 0.05]
LAST_CLEARANCE = 0.50  # mm, holgura por lado del último par [0.20..0.80; step 0.05]
CLEARANCE_STEP = 0.05  # mm, salto entre pares vecinos [choices: 0.025, 0.05, 0.1]
PIN_DIAMETER = 6.0  # mm, diámetro del fuste de todos los pines
PIN_LENGTH = 8.0  # mm, largo del fuste (de la punta a la base del cono)
HEAD_DIAMETER = 14.0  # mm, diámetro de la cabeza del pin
HEAD_THICKNESS = 2.0  # mm, grosor del disco de la cabeza
SOCKET_THICKNESS = 6.0  # mm, grosor de la placa: el largo de contacto pin-alojamiento
SOCKET_PITCH = 11.0  # mm, distancia entre centros de alojamientos vecinos
PIN_PITCH = 16.0  # mm, distancia entre centros de pines vecinos en la placa de impresión
EDGE_MARGIN = 3.0  # mm, de los bordes de la placa de alojamientos a los agujeros
PIN_ROW_GAP = 4.0  # mm, entre la placa de alojamientos y la fila de pines
LEAD_CHAMFER = 0.4  # mm, chaflán a 45° en la punta del pin y en la boca del alojamiento (cama)
LABEL_SIZE = 4.5  # mm, altura de la fuente de los rótulos (mayúsculas ≈ 3.3)
LABEL_HEIGHT = 0.6  # mm, relieve de los rótulos (3 capas de 0.2)
LABEL_CLEARANCE = 1.5  # mm, aire entre el rótulo y el agujero

NAME = "calibration-clearance"  # nombre base de los archivos exportados

# --- Derivados ---
PAIR_COUNT = round((LAST_CLEARANCE - FIRST_CLEARANCE) / CLEARANCE_STEP) + 1
CLEARANCES = tuple(round(FIRST_CLEARANCE + i * CLEARANCE_STEP, 3) for i in range(PAIR_COUNT))
SOCKET_DIAMETERS = tuple(round(PIN_DIAMETER + 2 * c, 3) for c in CLEARANCES)
CONE_HEIGHT = (HEAD_DIAMETER - PIN_DIAMETER) / 2  # mm, cono a 45° bajo la cabeza
HEAD_TOP = PIN_LENGTH + CONE_HEIGHT + HEAD_THICKNESS  # mm, altura total del pin
SOCKET_Y = EDGE_MARGIN + SOCKET_DIAMETERS[-1] / 2  # mm, eje Y de los alojamientos
LABEL_Y = SOCKET_Y + SOCKET_DIAMETERS[-1] / 2 + LABEL_CLEARANCE + LABEL_SIZE / 2  # mm, rótulos
SOCKET_DEPTH = LABEL_Y + LABEL_SIZE / 2 + EDGE_MARGIN  # mm, fondo de la placa (eje Y)
SOCKET_LENGTH = 2 * EDGE_MARGIN + (PAIR_COUNT - 1) * SOCKET_PITCH + SOCKET_DIAMETERS[-1]
PIN_Y = SOCKET_DEPTH + PIN_ROW_GAP + HEAD_DIAMETER / 2  # mm, eje Y de la fila de pines


def socket_x(index: int) -> float:
    """Posición X del eje del alojamiento `index`."""
    return EDGE_MARGIN + SOCKET_DIAMETERS[-1] / 2 + index * SOCKET_PITCH


def pin_x(index: int) -> float:
    """Posición X del eje del pin `index`, la fila centrada respecto a la placa."""
    row = (PAIR_COUNT - 1) * PIN_PITCH
    return SOCKET_LENGTH / 2 - row / 2 + index * PIN_PITCH


def label(clearance: float) -> str:
    return f"{clearance:.2f}"


def pin(index: int):
    """Un pin de pie sobre z=0: fuste, cono a 45° y cabeza plana con su rótulo."""
    x, centred = pin_x(index), (Align.CENTER, Align.CENTER, Align.MIN)
    body = Pos(x, PIN_Y, 0) * Cone(
        PIN_DIAMETER / 2 - LEAD_CHAMFER, PIN_DIAMETER / 2, LEAD_CHAMFER, align=centred
    )
    body += Pos(x, PIN_Y, LEAD_CHAMFER) * Cylinder(
        PIN_DIAMETER / 2, PIN_LENGTH - LEAD_CHAMFER, align=centred
    )
    body += Pos(x, PIN_Y, PIN_LENGTH) * Cone(
        PIN_DIAMETER / 2, HEAD_DIAMETER / 2, CONE_HEIGHT, align=centred
    )
    body += Pos(x, PIN_Y, PIN_LENGTH + CONE_HEIGHT) * Cylinder(
        HEAD_DIAMETER / 2, HEAD_THICKNESS, align=centred
    )
    body += raised_text(label(CLEARANCES[index]), LABEL_SIZE, LABEL_HEIGHT, x, PIN_Y, HEAD_TOP)
    return body


def build():
    """Devuelve el sólido sin exportar; los tests lo llaman directamente."""
    plate = Box(SOCKET_LENGTH, SOCKET_DEPTH, SOCKET_THICKNESS, align=(Align.MIN,) * 3)
    for i, diameter in enumerate(SOCKET_DIAMETERS):
        x = socket_x(i)
        plate -= Pos(x, SOCKET_Y, SOCKET_THICKNESS / 2) * Cylinder(
            diameter / 2, SOCKET_THICKNESS + 1
        )
        # Chaflán del lado de la cama (z = 0): la boca se ensancha hacia abajo.
        plate -= Pos(x, SOCKET_Y, 0) * Cone(
            diameter / 2 + LEAD_CHAMFER,
            diameter / 2,
            LEAD_CHAMFER,
            align=(Align.CENTER, Align.CENTER, Align.MIN),
        )
        plate += raised_text(
            label(CLEARANCES[i]), LABEL_SIZE, LABEL_HEIGHT, x, LABEL_Y, SOCKET_THICKNESS
        )
    return Compound([plate, *(pin(i) for i in range(PAIR_COUNT))])


if __name__ == "__main__":
    export_all(build(), __file__, NAME)
