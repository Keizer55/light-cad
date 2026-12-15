"""Packaging: the `light_cad` package, the `common` alias and the configurable projects folder."""

import importlib
import importlib.util
import pkgutil
import re
import subprocess
import sys
import tomllib
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]

PART = '''"""A tiny part for the packaging tests."""

from build123d import Box

LENGTH = 20.0  # mm, length (X axis)
COUNT = 2  # pieces, an integer parameter


def build():
    return Box(LENGTH, 10, 5)
'''


@pytest.fixture
def parts_dir(tmp_path):
    folder = tmp_path / "my_parts"
    (folder / "zz-packaging-probe").mkdir(parents=True)
    (folder / "zz-packaging-probe" / "probe.py").write_text(PART, encoding="utf-8")
    return folder


def test_common_alias_is_the_same_modules():
    pytest.importorskip("build123d")
    import common
    import light_cad

    names = [info.name for info in pkgutil.iter_modules(light_cad.__path__)]
    assert names
    for name in names:
        try:
            real = importlib.import_module(f"light_cad.{name}")
        except ImportError:  # an optional dependency is missing
            continue
        assert importlib.import_module(f"common.{name}") is real
        assert getattr(common, name) is real


def test_public_api_resolves_and_import_is_lazy():
    pytest.importorskip("build123d")
    import light_cad

    for name in light_cad.__all__:
        assert getattr(light_cad, name) is not None
    assert set(light_cad.__all__) <= set(dir(light_cad))
    assert isinstance(light_cad.__version__, str)
    probe = (
        "import sys, light_cad\n"
        "assert 'build123d' not in sys.modules\n"
        "from light_cad import tolerances\n"
        "assert 'build123d' not in sys.modules\n"
        "light_cad.piece_ids\n"
        "assert 'build123d' in sys.modules\n"
    )
    result = subprocess.run(
        [sys.executable, "-c", probe], cwd=ROOT, capture_output=True, text=True, timeout=120
    )
    assert result.returncode == 0, result.stderr


def test_part_from_projects_dir(parts_dir, tmp_path):
    pytest.importorskip("build123d")
    import light_cad
    from light_cad import measure

    piece = "zz-packaging-probe"
    assert piece not in light_cad.piece_ids()
    assert light_cad.piece_ids(projects_dir=parts_dir) == [piece]
    params = light_cad.discover_params(piece, projects_dir=parts_dir)
    assert [(p.name, p.default) for p in params] == [("LENGTH", 20.0), ("COUNT", 2)]

    assert light_cad.validate_request(piece, {"LENGTH": 30}, projects_dir=parts_dir) == (
        piece,
        {"LENGTH": 30.0},
    )
    with pytest.raises(light_cad.RequestError):
        light_cad.validate_request("nope", {}, projects_dir=parts_dir)
    with pytest.raises(light_cad.RequestError):
        light_cad.validate_request(piece, {"LENGTH": 1000}, projects_dir=parts_dir)
    with pytest.raises(light_cad.RequestError):
        light_cad.validate_request(piece, {"OTHER": 1}, projects_dir=parts_dir)
    with pytest.raises(light_cad.RequestError):  # without projects_dir the repo's folder is used
        light_cad.validate_request(piece, {})

    assert measure.size(light_cad.load_part(piece, projects_dir=parts_dir))[0] == pytest.approx(20)
    module = light_cad.load_module(piece, overrides={"LENGTH": 30}, projects_dir=parts_dir)
    assert measure.size(module.build())[0] == pytest.approx(30)
    assert light_cad.load_assembly(piece, projects_dir=parts_dir) is None

    out = tmp_path / "out"
    stl, glb = out / "probe.stl", out / "probe.glb"
    assert light_cad.export_to(module.build(), out, "probe")
    assert stl.is_file()
    light_cad.export_glb(module.build(), glb)
    assert glb.is_file()


def test_missing_projects_dir_is_explained(tmp_path):
    pytest.importorskip("build123d")
    import light_cad

    missing = tmp_path / "does-not-exist"
    with pytest.raises(FileNotFoundError, match="projects_dir") as error:
        light_cad.piece_ids(projects_dir=missing)
    assert str(missing) in str(error.value)
    with pytest.raises(FileNotFoundError, match="projects_dir"):
        light_cad.load_part("x", projects_dir=missing)


def test_requirement_pins_fall_inside_the_pyproject_ranges():
    requirements = pytest.importorskip("packaging.requirements")
    utils = pytest.importorskip("packaging.utils")
    pyproject = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    specs = [*pyproject["dependencies"]]
    for extra in pyproject["optional-dependencies"].values():
        specs += extra
    ranges = {}
    for text in specs:
        req = requirements.Requirement(text)
        ranges[utils.canonicalize_name(req.name)] = req.specifier

    pins = {}
    for raw in (ROOT / "requirements.txt").read_text(encoding="utf-8").splitlines():
        match = re.fullmatch(r"([A-Za-z0-9_.\-]+)==([^\s;]+)", raw.split("#", 1)[0].strip())
        if match:
            pins[utils.canonicalize_name(match.group(1))] = match.group(2)
    assert pins
    assert set(pins) == set(ranges)
    for name, version in pins.items():
        assert version in ranges[name], f"{name}=={version} is outside {ranges[name]}"


def test_requires_python_matches_doctor():
    spec = importlib.util.spec_from_file_location("lc_doctor", ROOT / "scripts" / "doctor.py")
    doctor = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(doctor)
    requires = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"][
        "requires-python"
    ]
    low, high = doctor.PYTHON_MIN, doctor.PYTHON_MAX
    assert requires == f">={low[0]}.{low[1]},<{high[0]}.{high[1] + 1}"
