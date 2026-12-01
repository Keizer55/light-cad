"""Harness del probe agent-render: ¿qué render deja a Claude ver bien la pieza?

Documento del probe, con el criterio de decisión y los rasgos que se puntúan:
docs/probes/agent-render.md

Genera 4 vistas PNG de 3 piezas con cada método y mide el tiempo por pieza:

    python scripts/probes/agent-render.py              # métodos a y b
    python scripts/probes/agent-render.py --methods a  # solo uno

La salida va a artifacts/probes/agent-render/<AAAAMMDD_HHMMSS>/<método>/<pieza>/<vista>.png,
con timings.json al lado. La evaluación de los PNG la hace un agente sin contexto (protocolo en
el documento del probe), no este script.
"""

import argparse
import json
import math
import statistics
import time
from datetime import datetime
from pathlib import Path

from build123d import (
    Axis,
    Box,
    Cylinder,
    Face,
    GeomType,
    Location,
    Pos,
    Vector,
    Wire,
    chamfer,
    extrude,
    fillet,
)
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[2]
OUT_ROOT = ROOT / "artifacts" / "probes" / "agent-render"

SIZE = 800  # px, lado de cada PNG
SUPERSAMPLE = 2  # factor de dibujo antes de reducir, para suavizar las líneas
MARGIN = 0.08  # fracción del lado que queda libre en cada borde

# Vista → (dirección desde el centro de la pieza hacia la cámara, vector "arriba").
VIEWS = {
    "iso": ((1, -1, 1), (0, 0, 1)),
    "front": ((0, -1, 0), (0, 0, 1)),
    "top": ((0, 0, 1), (0, 1, 0)),
    "side": ((1, 0, 0), (0, 0, 1)),
}


# --- Piezas de prueba (fixtures del probe, no piezas de projects/) ---


def build_example_box():
    """La caja de projects/example-box tal como se evaluó el 2026-10-24 (la pieza se borró el
    2026-12-01): 40 × 30 × 20, chaflán de 1.5 y agujero pasante de 8.3 (8 + HOLE_OVERSIZE de
    entonces, fijo aquí para que el probe se pueda repetir igual)."""
    part = chamfer(Box(40, 30, 20).edges(), length=1.5)
    part -= Cylinder(radius=8.3 / 2, height=20)
    return part


def build_bracket():
    """Escuadra en L, con el agujero de la pared descentrado a propósito (rasgo ⚠ 9)."""
    base = Box(50, 30, 5).moved(Location((25, 15, 2.5)))
    wall = Box(50, 5, 30).moved(Location((25, 27.5, 15)))
    part = base + wall

    # Nervio triangular en el rincón, centrado en X.
    profile = Face(Wire.make_polygon([(0, 25, 5), (0, 13, 5), (0, 25, 17)], close=True))
    part += extrude(profile, amount=2, both=True).moved(Location((25, 0, 0)))

    for x in (10, 40):
        part -= Cylinder(radius=2.5, height=5).moved(Location((x, 10, 2.5)))
    wall_hole = Cylinder(radius=3, height=5).moved(Location((12, 27.5, 21), (90, 0, 0)))
    part -= wall_hole
    return part


def build_flanged_bushing():
    """Buje con brida, redondeo en la unión y un plano en D (rasgo ⚠ 15)."""
    flange = Cylinder(radius=20, height=5).moved(Location((0, 0, 2.5)))
    body = Cylinder(radius=10, height=25).moved(Location((0, 0, 17.5)))
    part = flange + body

    junction = (
        part.edges()
        .filter_by(GeomType.CIRCLE)
        .filter_by_position(Axis.Z, 5, 5)
        .filter_by(lambda e: math.isclose(e.radius, 10, abs_tol=1e-6))
    )
    part = fillet(junction, radius=2)

    part -= Box(10, 30, 20).moved(Location((12, 0, 21)))  # deja un plano en x = 7
    part -= Cylinder(radius=4, height=30).moved(Location((0, 0, 15)))
    for angle in (0, 90, 180, 270):
        rad = math.radians(angle + 45)
        hole = Cylinder(radius=2, height=5).moved(Location((0, 0, 2.5)))
        part -= Pos(15 * math.cos(rad), 15 * math.sin(rad), 0) * hole
    return part


PIECES = {
    "example-box": build_example_box,
    "bracket": build_bracket,
    "flanged-bushing": build_flanged_bushing,
}


# --- Utilidades comunes a los métodos ---


def camera(part, view):
    """Devuelve (centro, posición de cámara, arriba) para una vista."""
    bbox = part.bounding_box()
    center = bbox.center()
    direction, up = VIEWS[view]
    distance = 4 * bbox.diagonal
    position = center + Vector(*direction).normalized() * distance
    return center, position, Vector(*up)


def edge_points(edge, segments=48):
    """Discretiza una arista en una polilínea (las rectas, con sus dos extremos)."""
    if edge.geom_type == GeomType.LINE:
        return [edge @ 0, edge @ 1]
    return [edge @ (i / segments) for i in range(segments + 1)]


# --- Método A: aristas proyectadas con build123d, dibujadas con Pillow ---


def project(part, view):
    center, position, up = camera(part, view)
    visible, hidden = part.project_to_viewport(position, up, center)
    as_2d = lambda edges: [[(p.X, p.Y) for p in edge_points(e)] for e in edges]  # noqa: E731
    return as_2d(visible), as_2d(hidden)


def dashed(draw, points, fill, width, dash=14, gap=10):
    """Dibuja una polilínea discontinua manteniendo el ritmo del trazo entre segmentos."""
    period, offset = dash + gap, 0.0
    for (x0, y0), (x1, y1) in zip(points, points[1:], strict=False):
        length = math.hypot(x1 - x0, y1 - y0)
        t = 0.0
        while t < length:
            phase = (offset + t) % period
            step = min((dash - phase) if phase < dash else (period - phase), length - t)
            if phase < dash:
                a, b = t / length, (t + step) / length
                draw.line(
                    [(x0 + (x1 - x0) * a, y0 + (y1 - y0) * a),
                     (x0 + (x1 - x0) * b, y0 + (y1 - y0) * b)],
                    fill=fill, width=width,
                )
            t += step
        offset = (offset + length) % period


def render_edges(part, out_dir):
    projections = {view: project(part, view) for view in VIEWS}

    # Misma escala en las 4 vistas, para que se puedan comparar proporciones.
    extent = 0.0
    for visible, hidden in projections.values():
        pts = [p for line in visible + hidden for p in line]
        xs, ys = [p[0] for p in pts], [p[1] for p in pts]
        extent = max(extent, max(xs) - min(xs), max(ys) - min(ys))
    canvas = SIZE * SUPERSAMPLE
    scale = canvas * (1 - 2 * MARGIN) / extent

    for view, (visible, hidden) in projections.items():
        pts = [p for line in visible + hidden for p in line]
        cx = (max(p[0] for p in pts) + min(p[0] for p in pts)) / 2
        cy = (max(p[1] for p in pts) + min(p[1] for p in pts)) / 2

        def to_px(line, cx=cx, cy=cy):
            return [(canvas / 2 + (x - cx) * scale, canvas / 2 - (y - cy) * scale) for x, y in line]

        image = Image.new("RGB", (canvas, canvas), "white")
        draw = ImageDraw.Draw(image)
        for line in hidden:
            dashed(draw, to_px(line), fill=(150, 150, 150), width=2 * SUPERSAMPLE)
        for line in visible:
            draw.line(to_px(line), fill=(0, 0, 0), width=3 * SUPERSAMPLE)
        image.resize((SIZE, SIZE), Image.LANCZOS).save(out_dir / f"{view}.png")


# --- Método B: malla sombreada con VTK/pyvista sin pantalla ---


def render_shaded(part, out_dir):
    import numpy as np
    import pyvista as pv

    vertices, triangles = part.tessellate(tolerance=0.02, angular_tolerance=0.1)
    points = np.array([(v.X, v.Y, v.Z) for v in vertices])
    faces = np.hstack([[3, *tri] for tri in triangles])
    mesh = pv.PolyData(points, faces)

    lines = [np.array([(p.X, p.Y, p.Z) for p in edge_points(e)]) for e in part.edges()]

    for view in VIEWS:
        center, position, up = camera(part, view)
        plotter = pv.Plotter(off_screen=True, window_size=(SIZE, SIZE))
        plotter.set_background("white")
        plotter.add_mesh(
            mesh, color=(0.72, 0.78, 0.86), smooth_shading=True, split_sharp_edges=True
        )
        for line in lines:
            plotter.add_mesh(pv.lines_from_points(line), color="black", line_width=2)
        plotter.enable_parallel_projection()
        plotter.camera_position = [tuple(position), tuple(center), tuple(up)]
        plotter.reset_camera()
        plotter.camera.zoom(1 - 2 * MARGIN)
        plotter.screenshot(str(out_dir / f"{view}.png"))
        plotter.close()


METHODS = {"a": render_edges, "b": render_shaded}


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--methods", nargs="+", choices=sorted(METHODS), default=["a", "b"])
    parser.add_argument("--runs", type=int, default=3, help="ejecuciones para la mediana")
    args = parser.parse_args()

    run_dir = OUT_ROOT / datetime.now().strftime("%Y%m%d_%H%M%S")
    parts = {name: build() for name, build in PIECES.items()}
    timings = {}
    for method in args.methods:
        timings[method] = {}
        for name, part in parts.items():
            out_dir = run_dir / method / name
            out_dir.mkdir(parents=True, exist_ok=True)
            seconds = []
            for _ in range(args.runs):
                start = time.perf_counter()
                METHODS[method](part, out_dir)
                seconds.append(time.perf_counter() - start)
            timings[method][name] = {"median_s": statistics.median(seconds), "runs_s": seconds}
            print(f"{method} {name}: {statistics.median(seconds):.2f} s (mediana de {args.runs})")

    (run_dir / "timings.json").write_text(json.dumps(timings, indent=2), encoding="utf-8")
    print(f"Salida: {run_dir}")


if __name__ == "__main__":
    main()
