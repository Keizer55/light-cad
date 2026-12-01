"""Render de una pieza en 4 vistas PNG para que el agente la vea.

Método elegido con el probe agent-render (docs/probes/agent-render.md): aristas proyectadas con
build123d, las visibles en trazo continuo y las ocultas en discontinuo, dibujadas con Pillow. Los
parámetros de dibujo son los que se evaluaron; cambiarlos es motivo para repetir el probe.

Ejecutar desde la raíz del repo:
    python scripts/render.py lotus11-rear-wheel

Deja iso.png, front.png, top.png y side.png en artifacts/renders/<pieza>/.
"""

import argparse
import math
import sys
from pathlib import Path

# Permite importar common/ al ejecutar el script directamente.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from build123d import GeomType, Shape, Vector
from PIL import Image, ImageDraw

from common.parts import ROOT, load_part

RENDERS_DIR = ROOT / "artifacts" / "renders"

SIZE = 800  # px, lado de cada PNG
SUPERSAMPLE = 2  # factor de dibujo antes de reducir, para suavizar las líneas
MARGIN = 0.08  # fracción del lado que queda libre en cada borde
VISIBLE_WIDTH = 3  # px, grosor de las aristas visibles
HIDDEN_WIDTH = 2  # px, grosor de las aristas ocultas
HIDDEN_COLOR = (150, 150, 150)  # gris de las aristas ocultas
DASH, GAP = 14, 10  # px a tamaño de dibujo, trazo y hueco de las aristas ocultas
CURVE_SEGMENTS = 48  # tramos con que se discretiza cada arista curva

# Vista → (dirección desde el centro de la pieza hacia la cámara, vector "arriba").
VIEWS = {
    "iso": ((1, -1, 1), (0, 0, 1)),
    "front": ((0, -1, 0), (0, 0, 1)),
    "top": ((0, 0, 1), (0, 1, 0)),
    "side": ((1, 0, 0), (0, 0, 1)),
}


def _edge_points(edge):
    if edge.geom_type == GeomType.LINE:
        return [edge @ 0, edge @ 1]
    return [edge @ (i / CURVE_SEGMENTS) for i in range(CURVE_SEGMENTS + 1)]


def _project(part, view):
    """Aristas (visibles, ocultas) de una vista, como polilíneas 2D."""
    bbox = part.bounding_box()
    center = bbox.center()
    direction, up = VIEWS[view]
    position = center + Vector(*direction).normalized() * 4 * bbox.diagonal
    visible, hidden = part.project_to_viewport(position, Vector(*up), center)

    def as_2d(edges):
        return [[(p.X, p.Y) for p in _edge_points(e)] for e in edges]

    return as_2d(visible), as_2d(hidden)


def _dashed(draw, points, fill, width):
    """Dibuja una polilínea discontinua manteniendo el ritmo del trazo entre segmentos."""
    period, offset = DASH + GAP, 0.0
    for (x0, y0), (x1, y1) in zip(points, points[1:], strict=False):
        length = math.hypot(x1 - x0, y1 - y0)
        t = 0.0
        while t < length:
            phase = (offset + t) % period
            step = min((DASH - phase) if phase < DASH else (period - phase), length - t)
            if phase < DASH:
                a, b = t / length, (t + step) / length
                draw.line(
                    [(x0 + (x1 - x0) * a, y0 + (y1 - y0) * a),
                     (x0 + (x1 - x0) * b, y0 + (y1 - y0) * b)],
                    fill=fill, width=width,
                )
            t += step
        offset = (offset + length) % period


def render(part: Shape, out_dir: Path) -> list[Path]:
    """Dibuja las 4 vistas de `part` en out_dir y devuelve las rutas de los PNG."""
    out_dir.mkdir(parents=True, exist_ok=True)
    projections = {view: _project(part, view) for view in VIEWS}

    # Misma escala en las 4 vistas, para que se puedan comparar proporciones.
    extent = 0.0
    for visible, hidden in projections.values():
        pts = [p for line in visible + hidden for p in line]
        xs, ys = [p[0] for p in pts], [p[1] for p in pts]
        extent = max(extent, max(xs) - min(xs), max(ys) - min(ys))
    canvas = SIZE * SUPERSAMPLE
    scale = canvas * (1 - 2 * MARGIN) / extent

    paths = []
    for view, (visible, hidden) in projections.items():
        pts = [p for line in visible + hidden for p in line]
        cx = (max(p[0] for p in pts) + min(p[0] for p in pts)) / 2
        cy = (max(p[1] for p in pts) + min(p[1] for p in pts)) / 2

        def to_px(line, cx=cx, cy=cy):
            return [(canvas / 2 + (x - cx) * scale, canvas / 2 - (y - cy) * scale) for x, y in line]

        image = Image.new("RGB", (canvas, canvas), "white")
        draw = ImageDraw.Draw(image)
        for line in hidden:
            _dashed(draw, to_px(line), fill=HIDDEN_COLOR, width=HIDDEN_WIDTH * SUPERSAMPLE)
        for line in visible:
            draw.line(to_px(line), fill=(0, 0, 0), width=VISIBLE_WIDTH * SUPERSAMPLE)

        path = out_dir / f"{view}.png"
        image.resize((SIZE, SIZE), Image.LANCZOS).save(path)
        paths.append(path)
    return paths


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("piece", help="carpeta de projects/, p. ej. lotus11-rear-wheel")
    parser.add_argument("--script", help="script de la pieza si la carpeta tiene más de uno")
    parser.add_argument(
        "--out", type=Path, help="carpeta de salida (por defecto artifacts/renders/<pieza>/)"
    )
    args = parser.parse_args()

    out_dir = args.out or RENDERS_DIR / args.piece
    for path in render(load_part(args.piece, args.script), out_dir):
        print(f"Render: {path}")


if __name__ == "__main__":
    main()
