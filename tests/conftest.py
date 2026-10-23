"""Fixtures compartidas.

Regla del estándar: ningún test lee ni escribe estado real (base de datos, ficheros de
configuración que edita la app, carpetas de datos). Todo pasa en tmp_path.
"""

import pytest


@pytest.fixture(autouse=True)
def _isolated_cwd(tmp_path, monkeypatch):
    """Cada test corre en su propio directorio temporal."""
    monkeypatch.chdir(tmp_path)
    return tmp_path
