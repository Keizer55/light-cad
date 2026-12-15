"""light_cad/label.py: el texto en relieve se funde con la pieza y sobresale lo pedido."""

import pytest

pytest.importorskip("build123d")

from build123d import Box  # noqa: E402

from light_cad import measure  # noqa: E402
from light_cad.label import raised_text  # noqa: E402


def test_raised_text_fuses_and_stands_proud_by_its_height():
    plate = Box(30, 10, 2)  # su cara superior está en z = 1
    labelled = plate + raised_text("0.10", 3.0, 0.6, 0, 0, 1)
    assert labelled.is_valid
    assert len(labelled.solids()) == 1
    assert labelled.volume > plate.volume
    assert measure.size(labelled)[2] == pytest.approx(2.6)
