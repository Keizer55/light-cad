"""Worker de exportación STL para FEAther: lee la petición de stdin, escribe JSON.

Lo lanza scripts/serve_catalog.py en un subproceso (como validate.py) para
que el servidor no importe build123d. Petición: {"piece": ..., "params": {...},
"block": ... (opcional)} ya validada por el servidor (el nombre del bloque lo
comprueba `export_part`). Respuesta en stdout: {"filename": ...,
"fingerprint": ..., "stl_base64": ...}. El nombre lleva el id de la pieza y
los 12 primeros caracteres de la huella de construcción, para saber a qué
versión exacta corresponde el STL que se arrastra a FEAther. Con un bloque, va
también en el nombre, solo con los caracteres `[A-Za-z0-9_-]`.
"""

import base64
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from light_cad.export import export_part
from light_cad.parts import RequestError


def build_payload(piece: str, params: dict, block: str | None = None) -> dict:
    """STL bytes for `piece`/`params` as a JSON-ready dict (base64 + fingerprint)."""
    result = export_part(piece, "stl", params, block=block)
    fingerprint = result.get("fingerprint") or ""
    short = fingerprint[:12] or "sin-huella"
    safe_block = re.sub(r"[^A-Za-z0-9_-]", "", block or "")
    stem = f"{piece}-{safe_block}" if safe_block else piece
    return {
        "filename": f"{stem}-{short}.stl",
        "fingerprint": fingerprint,
        "stl_base64": base64.b64encode(result["data"]).decode("ascii"),
    }


def main() -> int:
    request = json.loads(sys.stdin.read())
    try:
        payload = build_payload(
            request["piece"], request.get("params") or {}, request.get("block")
        )
    except RequestError as error:
        print(json.dumps({"error": str(error)}))
        return 4
    print(json.dumps(payload))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
