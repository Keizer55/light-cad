"""Worker de validación para el catálogo: lee la petición de stdin y escribe JSON.

Lo lanza scripts/serve_catalog.py en un subproceso (como regenerate.py) para
que el servidor no importe build123d. Petición:
{"action": "status"|"validate", "piece": ..., "params": {...},
 "note": "...", "override": false}. Respuesta: el informe de
light_cad.validation en stdout. Si validar exige override y no viene, sale
con código 3 y {"error": ..., "report": ...} en stdout.
"""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from light_cad.parts import RequestError
from light_cad.validation import ValidationRefused, validate_piece, validation_status


def main() -> int:
    request = json.loads(sys.stdin.read())
    piece = request["piece"]
    params = request.get("params") or {}
    try:
        if request.get("action") == "validate":
            result = validate_piece(
                piece,
                params,
                note=request.get("note") or None,
                override=bool(request.get("override")),
            )
        else:
            result = validation_status(piece, params)
    except ValidationRefused as error:
        print(json.dumps({"error": str(error), "report": error.report}))
        return 3
    except RequestError as error:
        print(json.dumps({"error": str(error)}))
        return 4
    print(json.dumps(result))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
