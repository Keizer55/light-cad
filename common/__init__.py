"""Deprecated alias of `light_cad` (the package was called `common` until 2026-12-15).

Parts kept outside git still do `from common.export import export_all` or `from common import
measure`. Every `common.X` is the same module object as `light_cad.X`. This folder is not shipped
in the wheel.
"""

import importlib
import pkgutil
import sys

import light_cad

for _info in pkgutil.iter_modules(light_cad.__path__):
    try:
        _module = importlib.import_module(f"light_cad.{_info.name}")
    except ImportError:  # an optional dependency is missing: that submodule stays unavailable
        continue
    sys.modules[f"{__name__}.{_info.name}"] = _module
    globals()[_info.name] = _module
