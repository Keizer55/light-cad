"""web/viewer.js es un módulo autónomo que el servidor alojado copia byte a byte."""

import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
VIEWER = ROOT / "web" / "viewer.js"


def test_viewer_imports_only_three():
    source = VIEWER.read_text(encoding="utf-8")
    imports = re.findall(r"""(?:\bfrom\s+|\bimport\s*\(?\s*)["']([^"']+)["']""", source)
    assert imports
    assert all(name == "three" or name.startswith("three/addons/") for name in imports), imports


def test_built_catalog_includes_viewer(tmp_path):
    pytest.importorskip("build123d")
    from scripts.build_catalog import build_catalog

    # Sin piezas: solo interesa la copia de web/.
    build_catalog(tmp_path / "site", projects_dir=tmp_path, versions_dir=tmp_path / "versions")
    assert (tmp_path / "site" / "viewer.js").read_bytes() == VIEWER.read_bytes()
