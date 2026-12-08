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


def test_pieces_are_tall_enough_for_the_whole_joint(sample, lamp):
    assert sample.PLUG_HEIGHT >= lamp.JOINT_DEPTH
    assert sample.SOCKET_HEIGHT >= lamp.JOINT_DEPTH


def test_plan_is_the_lamp_plan(sample, lamp, blocks):
    assert measure.size(blocks["socket"])[:2] == pytest.approx(
        measure.size(lamp.build_bottom())[:2]
    )
    assert measure.size(blocks["plug"])[:2] == pytest.approx(
        measure.size(lamp.build_middle())[:2]
    )
    assert measure.size(blocks["plug"])[2] == pytest.approx(sample.PLUG_HEIGHT)
    assert measure.size(blocks["socket"])[2] == pytest.approx(sample.SOCKET_HEIGHT)


def test_joint_measures_what_the_readme_says(sample, lamp):
    """Falda, holgura y tubo, medidos de fuera a dentro en la cara larga del frente."""
    assembled = sample.build()
    reach = lamp.face_normal_offset()
    z = sample.SOCKET_HEIGHT - lamp.JOINT_DEPTH / 2
    skirt = (0, -reach + lamp.SKIRT / 2, z)
    gap = (0, -reach + lamp.SKIRT + lamp.CLEARANCE_PRESS / 2, z)
    tube = (0, -reach + lamp.tube_inset() + lamp.WALL / 2, z)
    assert measure.thickness(assembled, skirt, Y) == pytest.approx(lamp.SKIRT)
    assert measure.gap(assembled, gap, Y) == pytest.approx(lamp.CLEARANCE_PRESS)
    assert measure.thickness(assembled, tube, Y) == pytest.approx(lamp.WALL)


def test_widths_across_the_plan_match_the_readme(sample, lamp, blocks):
    """Las anchuras que se miden con el calibre: cara larga a cara de corte opuesta."""
    plug, socket = blocks["plug"], blocks["socket"]
    z_joint = sample.SOCKET_HEIGHT - lamp.JOINT_DEPTH / 2
    outer = measure.size(socket)[1]
    socket_inner = measure.gap(socket, (0, 0, z_joint), Y)
    tube_outer = measure.size(plug)[1]
    assert outer == pytest.approx(121.24, abs=0.01)
    assert socket_inner == pytest.approx(118.84, abs=0.01)
    assert tube_outer == pytest.approx(118.64, abs=0.01)
    assert (socket_inner - tube_outer) / 2 == pytest.approx(lamp.CLEARANCE_PRESS, abs=1e-4)


def test_assembled_pieces_do_not_overlap(sample, blocks):
    parts = sample.assembly()
    overlap = parts["plug"] & parts["socket"]
    assert overlap is None or overlap.volume == pytest.approx(0, abs=1e-6)
