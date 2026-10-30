"""Medidas críticas de projects/lamp-fit-sample/: la junta de la lámpara, y nada más que ella."""

import pytest

pytest.importorskip("build123d")

from common import measure  # noqa: E402
from common.parts import load_module  # noqa: E402

Y = (0, 1, 0)


@pytest.fixture(scope="module")
def sample():
    return load_module("lamp-fit-sample")


@pytest.fixture(scope="module")
def lamp(sample):
    return sample.lamp


@pytest.fixture(scope="module")
def blocks(sample):
    return sample.blocks()


def test_each_piece_is_one_valid_solid(blocks):
    for name, block in blocks.items():
        assert block.is_valid, name
        assert len(block.solids()) == 1, name


def test_pieces_are_tall_enough_for_the_whole_lip(sample, lamp):
    assert sample.PLUG_HEIGHT >= lamp.LIP_ANCHOR
    assert sample.SOCKET_HEIGHT >= lamp.LIP_HEIGHT


def test_plan_is_the_lamp_plan(sample, lamp, blocks):
    lamp_size = measure.size(lamp.build_middle())
    for name, block in blocks.items():
        assert measure.size(block)[:2] == pytest.approx(lamp_size[:2]), name
    assert measure.size(blocks["plug"])[2] == pytest.approx(sample.PLUG_HEIGHT + lamp.LIP_HEIGHT)
    assert measure.size(blocks["socket"])[2] == pytest.approx(sample.SOCKET_HEIGHT)


def test_joint_measures_what_the_readme_says(sample, lamp):
    """Holgura, reborde y pared, medidos de fuera a dentro en la cara larga del frente."""
    assembled = sample.build()
    reach = lamp.face_normal_offset()
    z = sample.PLUG_HEIGHT + lamp.LIP_HEIGHT / 2
    wall = (0, -reach + lamp.WALL / 2, z)
    gap = (0, -reach + lamp.WALL + lamp.CLEARANCE_PRESS / 2, z)
    lip = (0, -reach + lamp.WALL + lamp.CLEARANCE_PRESS + lamp.LIP_WALL / 2, z)
    assert measure.thickness(assembled, wall, Y) == pytest.approx(lamp.WALL)
    assert measure.gap(assembled, gap, Y) == pytest.approx(lamp.CLEARANCE_PRESS)
    assert measure.thickness(assembled, lip, Y) == pytest.approx(lamp.LIP_WALL)


def test_widths_across_the_plan_match_the_readme(sample, lamp, blocks):
    """Las anchuras que se miden con el calibre: cara larga a cara de corte opuesta."""
    plug, socket = blocks["plug"], blocks["socket"]
    z_lip = sample.PLUG_HEIGHT + lamp.LIP_HEIGHT / 2
    outer = measure.size(socket)[1]
    socket_inner = measure.gap(socket, (0, 0, sample.SOCKET_HEIGHT / 2), Y)
    lip_outer = measure.gap(plug, (0, 0, z_lip), Y) + 2 * lamp.LIP_WALL
    assert outer == pytest.approx(121.24, abs=0.01)
    assert socket_inner == pytest.approx(outer - 2 * lamp.WALL)
    assert lip_outer == pytest.approx(outer - 2 * (lamp.WALL + lamp.CLEARANCE_PRESS))
    assert (socket_inner - lip_outer) / 2 == pytest.approx(lamp.CLEARANCE_PRESS)


def test_assembled_pieces_do_not_overlap(sample, blocks):
    parts = sample.assembly()
    assert (parts["plug"] & parts["socket"]).volume == pytest.approx(0, abs=1e-6)
