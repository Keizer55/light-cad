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


@pytest.fixture(scope="session")
def built():
    """`built(piece, script=None)`: el sólido de build() de la pieza, construido una vez por sesión.

    Construir una probeta de calibración cuesta segundos y varios ficheros de tests la piden.
    Todos reciben el mismo objeto: un test que necesite moverlo o cambiarlo construye el suyo.
    """
    cache = {}

    def get(piece: str, script: str | None = None):
        from light_cad.parts import load_module

        module = load_module(piece, script)  # barato: solo define parámetros y funciones
        if module.__file__ not in cache:  # con o sin `script`, el mismo fichero es la misma pieza
            cache[module.__file__] = module.build()
        return cache[module.__file__]

    return get
