"""Piezas que cuentan para los tests: las del repo, no las privadas que solo viven en disco.

Desde la T08 (2026-12-09) algunas piezas están en `.gitignore` y no se suben al repo público,
pero siguen en `projects/` en la máquina del usuario. Los tests que recorren todas las piezas
o que esperan una lista exacta usan `public_piece_ids()`, para dar lo mismo en un clon limpio
que en esa máquina. Sin git, no se excluye nada.
"""

import subprocess
from pathlib import Path

from light_cad.parts import piece_ids

ROOT = Path(__file__).resolve().parents[1]


def is_private(piece: str) -> bool:
    """True si la carpeta de la pieza está ignorada por git (`git check-ignore`)."""
    try:
        result = subprocess.run(
            ["git", "check-ignore", "-q", f"projects/{piece}/"],
            cwd=ROOT,
            capture_output=True,
            check=False,
        )
    except OSError:  # git no instalado
        return False
    return result.returncode == 0


def public_piece_ids() -> list[str]:
    """`piece_ids()` sin las piezas privadas."""
    return [piece for piece in piece_ids() if not is_private(piece)]
