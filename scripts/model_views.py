"""Cuatro vistas PNG de un modelo de referencia (STL o STEP) y su tamaño.

Para que el agente vea el objeto que una pieza nueva debe sostener. Un STEP se dibuja con el
mismo render de aristas que usa scripts/render.py; un STL (miles de triángulos) se dibuja como
malla con sombreado plano, con Pillow y numpy, de lejos a cerca.

Ejecutar desde la raíz del repo:
    python scripts/model_views.py projects/<borrador>/modelos/modelo-1.stl

Deja iso.png, front.png, top.png y side.png en artifacts/renders/models/<borrador>-<fichero>/.
"""

import argparse
import sys
from pathlib import Path

# Permite importar light_cad/ y scripts/ al ejecutar el script directamente.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import numpy as np
from PIL import Image, ImageDraw

from light_cad import refmodel
from scripts.render import MARGIN, SIZE, VIEWS

ROOT = Path(__file__).resolve().parents[1]
MODELS_DIR = ROOT / "artifacts" / "renders" / "models"

MAX_DRAWN = 400_000  # triángulos como máximo por vista; si hay más se dibuja una muestra
SAMPLE_SEED = 0  # semilla fija de la muestra, para que el resultado se repita
SUPERSAMPLE = 2  # factor de dibujo antes de reducir
AMBIENT = 0.25  # fracción de luz que recibe una cara de canto
BACK_FACTOR = 0.45  # las caras traseras se dibujan así de oscuras
BASE_GREY = 215  # gris de una cara de frente a la cámara
LABEL_COLOR = (40, 40, 40)

STEP_SUFFIXES = {".step", ".stp"}


class ModelError(Exception):
    """El fichero no es un STL ni un STEP legible."""


def _camera(view):
    direction, up = VIEWS[view]
    d = np.array(direction, dtype=float)
    d /= np.linalg.norm(d)
    right = np.cross(-d, np.array(up, dtype=float))
    right /= np.linalg.norm(right)
    true_up = np.cross(right, -d)
    return d, right, true_up


def _size_label(low, high):
    sx, sy, sz = (h - lo for lo, h in zip(low, high, strict=True))
    return f"{sx:.1f} x {sy:.1f} x {sz:.1f} mm"


def _stamp(image, label):
    ImageDraw.Draw(image).text((12, 10), label, fill=LABEL_COLOR)


def render_mesh(triangles, out_dir: Path, label: str) -> tuple[list[Path], int]:
    """Dibuja las 4 vistas de una malla; devuelve rutas y triángulos dibujados."""
    out_dir.mkdir(parents=True, exist_ok=True)
    drawn = triangles
    if len(triangles) > MAX_DRAWN:
        rng = np.random.default_rng(SAMPLE_SEED)
        drawn = triangles[rng.choice(len(triangles), MAX_DRAWN, replace=False)]

    cross = np.cross(drawn[:, 1] - drawn[:, 0], drawn[:, 2] - drawn[:, 0])
    lengths = np.linalg.norm(cross, axis=1, keepdims=True)
    normals = np.divide(cross, lengths, out=np.zeros_like(cross), where=lengths > 0)

    cameras = {view: _camera(view) for view in VIEWS}
    # Misma escala en las 4 vistas, medida con todos los triángulos.
    corners = triangles.reshape(-1, 3)
    extent = 0.0
    for _, right, up in cameras.values():
        for axis in (right, up):
            proj = corners @ axis
            extent = max(extent, float(proj.max() - proj.min()))
    if extent <= 0:
        extent = 1.0
    canvas = SIZE * SUPERSAMPLE
    scale = canvas * (1 - 2 * MARGIN) / extent

    paths = []
    for view, (d, right, up) in cameras.items():
        px = drawn @ right  # (n, 3)
        py = drawn @ up
        depth = (drawn @ d).mean(axis=1)
        all_x, all_y = corners @ right, corners @ up
        cx = (all_x.max() + all_x.min()) / 2
        cy = (all_y.max() + all_y.min()) / 2
        sx = canvas / 2 + (px - cx) * scale
        sy = canvas / 2 - (py - cy) * scale

        facing = normals @ d
        light = AMBIENT + (1 - AMBIENT) * np.abs(facing)
        light = np.where(facing >= 0, light, light * BACK_FACTOR)
        grey = np.clip(light * BASE_GREY, 0, 255).astype(np.uint8)

        order = np.argsort(depth, kind="stable")  # lejos primero
        coords = np.stack([sx, sy], axis=2)[order].reshape(-1, 6).tolist()
        shades = grey[order].tolist()

        image = Image.new("RGB", (canvas, canvas), "white")
        draw = ImageDraw.Draw(image)
        for pts, g in zip(coords, shades, strict=True):
            draw.polygon(pts, fill=(g, g, g))
        image = image.resize((SIZE, SIZE), Image.LANCZOS)
        _stamp(image, label)
        path = out_dir / f"{view}.png"
        image.save(path)
        paths.append(path)
    return paths, len(drawn)


def _default_out(path: Path) -> Path:
    parent = path.parent
    draft = parent.parent.name if parent.name == "modelos" else parent.name
    return MODELS_DIR / f"{draft}-{path.stem}"


def _stamp_files(paths, label):
    for path in paths:
        image = Image.open(path).convert("RGB")
        _stamp(image, label)
        image.save(path)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("file", type=Path, help="modelo .stl, .step o .stp")
    parser.add_argument("--out", type=Path, help="carpeta de salida")
    args = parser.parse_args(argv)

    path = args.file
    out_dir = args.out or _default_out(path.resolve())
    try:
        if path.suffix.lower() in STEP_SUFFIXES:
            from build123d import import_step

            from scripts.render import render

            shape = import_step(str(path))
            box = shape.bounding_box()
            low = (box.min.X, box.min.Y, box.min.Z)
            high = (box.max.X, box.max.Y, box.max.Z)
            label = _size_label(low, high)
            paths = render(shape, out_dir)
            _stamp_files(paths, label)
            count = None
        elif path.suffix.lower() == ".stl":
            triangles = refmodel.read_stl(path.read_bytes())
            low, high = refmodel.bounding_box(triangles)
            label = _size_label(low, high)
            paths, drawn = render_mesh(triangles, out_dir, label)
            count = len(triangles)
        else:
            raise ModelError("not an STL or STEP file")
    except ModelError as exc:
        print(f"Error: {path}: {exc}", file=sys.stderr)
        return 2
    except Exception as exc:  # noqa: BLE001 - cualquier fallo de lectura es un error de una línea
        message = " ".join(str(exc).split()) or type(exc).__name__
        print(f"Error: {path}: {message}", file=sys.stderr)
        return 2

    size = tuple(h - lo for lo, h in zip(low, high, strict=True))
    print("Bounding box min: " + " ".join(f"{v:.3f}" for v in low))
    print("Bounding box max: " + " ".join(f"{v:.3f}" for v in high))
    print("Size (mm): " + " x ".join(f"{v:.1f}" for v in size))
    if count is not None:
        print(f"Triangles: {count}")
        if drawn < count:
            print(f"Drawn a random sample of {drawn} triangles (seed {SAMPLE_SEED})")
    for p in paths:
        print(f"Render: {p}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
