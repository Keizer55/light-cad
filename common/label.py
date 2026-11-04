"""Texto en relieve para rotular las piezas de calibración. Todo en mm.

Lo usan `calibration-holes`, `calibration-clearance` y `calibration-walls` (extraído por repetirse
en tres piezas). El texto es en negrita para que el trazo salga más grueso que la boquilla de
0.4 mm; aun así un relieve de menos de ~3 mm de altura de letra no se lee impreso, y esa
comprobación se hace en el render y en la impresión, no aquí.
"""

from build123d import Align, FontStyle, Pos, Shape, Text, extrude

# El relieve se hunde esto en la pieza para que la unión booleana no deje una cara común.
SINK = 0.1  # mm, cuánto se mete el texto en la superficie sobre la que se apoya


def raised_text(text: str, size: float, height: float, x: float, y: float, z: float) -> Shape:
    """Texto centrado en (x, y), con su base en la altura `z` y `height` mm de relieve sobre ella.

    `size` es la altura de fuente en mm (la altura de las mayúsculas ronda el 73 % de ella).
    """
    glyphs = Text(
        text,
        font_size=size,
        font_style=FontStyle.BOLD,
        align=(Align.CENTER, Align.CENTER),
    )
    return Pos(x, y, z - SINK) * extrude(glyphs, amount=height + SINK)
