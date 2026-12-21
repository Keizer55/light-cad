"""Critical measures of projects/lens-stand/: base size and saddle clearance."""

import math

import pytest

pytest.importorskip("build123d")

from light_cad import measure  # noqa: E402
from light_cad.parts import load_module  # noqa: E402


@pytest.fixture(scope="module")
def stand():
    return load_module("lens-stand")


@pytest.fixture(scope="module")
def part(built):
    return built("lens-stand")


def test_is_one_valid_solid(part):
    assert part.is_valid
    assert len(part.solids()) == 1


def test_base_size_and_height(stand, part):
    length, width, height = measure.size(part)
    assert length == pytest.approx(stand.BASE_LENGTH)
    assert width == pytest.approx(stand.BASE_WIDTH)
    # Rim of the higher (smaller-diameter) saddle: axis height minus radius at the wrap angle.
    radius = min(stand.FRONT_DIAMETER, stand.REAR_DIAMETER) / 2 + stand.RADIAL_CLEARANCE
    rim = stand.AXIS_HEIGHT - radius * math.cos(math.radians(stand.SADDLE_HALF_ANGLE))
    assert height == pytest.approx(rim, abs=0.01)


def test_barrel_clears_the_base(stand):
    lowest = stand.AXIS_HEIGHT - max(stand.FRONT_DIAMETER, stand.REAR_DIAMETER) / 2
    assert lowest > stand.BASE_THICKNESS


def test_supports_inside_base_front_first(stand):
    assert 0 < stand.FRONT_SUPPORT_FROM_END < stand.REAR_SUPPORT_FROM_END
    assert stand.REAR_SUPPORT_FROM_END < stand.BASE_LENGTH
