"""light-cad: parts designed as code (build123d), measured and exported for FDM printing.

The public API is loaded lazily (PEP 562), so `import light_cad` does not import build123d.
Submodules (`light_cad.measure`, `light_cad.tolerances`, ...) import as usual.
"""

import importlib
from importlib import metadata

try:
    __version__ = metadata.version("light-cad")
except metadata.PackageNotFoundError:  # a plain clone, not installed
    __version__ = "0+unknown"

# name -> submodule that defines it
_LAZY = {
    "Assembly": "parts",
    "Param": "parts",
    "RequestError": "parts",
    "piece_ids": "parts",
    "discover_params": "parts",
    "param_schema": "parts",
    "validate_request": "parts",
    "load_module": "parts",
    "load_part": "parts",
    "load_assembly": "parts",
    "cache_builders": "parts",
    "part_blocks": "parts",
    "export_all": "export",
    "export_to": "export",
    "export_glb": "export",
    "export_part": "export",
    "export_bytes": "export",
    "create_draft": "newpiece",
    "NewPieceError": "newpiece",
    "inspect_part": "report",
    "build_identity": "identity",
    "build_fingerprint": "identity",
    "validation_state": "validation",
    "validation_status": "validation",
    "validate_piece": "validation",
    "ValidationRefused": "validation",
    "ProjectError": "projects",
    "list_projects": "projects",
    "get_project": "projects",
    "create_project": "projects",
    "update_project": "projects",
    "delete_project": "projects",
    "create_variant": "projects",
    "update_variant": "projects",
    "duplicate_variant": "projects",
    "delete_variant": "projects",
    "read_variant": "projects",
    "read_piece_meta": "projects",
    "StockError": "stock",
    "list_stock": "stock",
    "save_stock_item": "stock",
    "save_stock_items": "stock",
    "delete_stock_item": "stock",
    "stock_summary": "stock",
}

__all__ = ["__version__", *_LAZY]


def __getattr__(name: str):
    module = _LAZY.get(name)
    if module is None:
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
    value = getattr(importlib.import_module(f"{__name__}.{module}"), name)
    globals()[name] = value
    return value


def __dir__() -> list[str]:
    return sorted([*globals(), *_LAZY])
