"""Render de una pieza en 4 vistas PNG para que el agente la vea.

Método elegido con el probe agent-render (docs/probes/agent-render.md): aristas proyectadas con
build123d, las visibles en trazo continuo y las ocultas en discontinuo, dibujadas con Pillow. Los
parámetros de dibujo son los que se evaluaron; cambiarlos es motivo para repetir el probe.

Ejecutar desde la raíz del repo:
    python scripts/render.py calibration-fit

Deja iso.png, front.png, top.png y side.png en artifacts/renders/<pieza>/.
"""

import argparse
import math
import sys
from dataclasses import dataclass
from pathlib import Path

# Permite importar light_cad/ al ejecutar el script directamente.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from build123d import GeomType, Shape, Vector
from PIL import Image, ImageDraw, ImageFont

from light_cad import spec
from light_cad.parts import ROOT, load_module, load_part, part_blocks

RENDERS_DIR = ROOT / "artifacts" / "renders"

SIZE = 800  # px, lado de cada PNG
SUPERSAMPLE = 2  # factor de dibujo antes de reducir, para suavizar las líneas
MARGIN = 0.08  # fracción del lado que queda libre en cada borde
VISIBLE_WIDTH = 3  # px, grosor de las aristas visibles
HIDDEN_WIDTH = 2  # px, grosor de las aristas ocultas
HIDDEN_COLOR = (150, 150, 150)  # gris de las aristas ocultas
DASH, GAP = 14, 10  # px a tamaño de dibujo, trazo y hueco de las aristas ocultas
CURVE_SEGMENTS = 48  # tramos con que se discretiza cada arista curva

DIM_SIZE = 1000  # px, lado de cada PNG acotado
DIM_OVERALL_COLOR = (37, 99, 235)  # azul: cotas generales de la caja envolvente
DIM_SPEC_COLOR = (190, 18, 60)  # carmesí (--dim): cotas críticas de la especificación
DIM_EXT_OVERALL = (147, 179, 245)
DIM_EXT_SPEC = (229, 148, 168)
DIM_META_COLOR = (90, 98, 108)
DIM_LINE_WIDTH = 2  # px a escala 1x
DIM_ARROW_LEN = 9  # px a escala 1x
DIM_ARROW_HALF = 4  # px a escala 1x

# Vista → (dirección desde el centro de la pieza hacia la cámara, vector "arriba").
VIEWS = {
    "iso": ((1, -1, 1), (0, 0, 1)),
    "front": ((0, -1, 0), (0, 0, 1)),
    "top": ((0, 0, 1), (0, 1, 0)),
    "side": ((1, 0, 0), (0, 0, 1)),
}
VIEW_TITLES = {
    "iso": "Isométrica",
    "front": "Frontal (X × Z)",
    "top": "Superior (X × Y)",
    "side": "Lateral (Y × Z)",
}


@dataclass(frozen=True)
class Dimension:
    """Cota crítica 3D medida sobre el sólido (coordenadas CAD en mm)."""

    label: str
    start: tuple[float, float, float]
    end: tuple[float, float, float]
    prefix: str = ""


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


def _project_all(part: Shape) -> dict[str, tuple[list, list]]:
    """Proyecta visible/oculta para las 4 vistas estándar."""
    return {view: _project(part, view) for view in VIEWS}


def _view_basis(view: str) -> tuple[Vector, Vector, Vector]:
    """Base ortonormal (view_dir, right, true_up) de la cámara de `view`."""
    direction, up = VIEWS[view]
    view_dir = Vector(*direction).normalized()
    up_vec = Vector(*up).normalized()
    right = up_vec.cross(view_dir).normalized()
    true_up = view_dir.cross(right).normalized()
    return view_dir, right, true_up


def _fmt_mm(value: float) -> str:
    """Formatea una medida en mm sin ceros finales sobrantes."""
    rounded = round(value, 2)
    if abs(rounded - round(rounded)) < 1e-6:
        return str(round(rounded))
    return f"{rounded:.2f}".rstrip("0").rstrip(".")


def dimensions_from_rows(rows: list[dict]) -> list[Dimension]:
    """Convierte filas de `light_cad.spec.dimensions()` con extremos 3D en `Dimension`."""
    dims = []
    for row in rows:
        ends = row.get("ends")
        if not ends or len(ends) != 2:
            continue
        value = str(row.get("value", "")).lstrip()
        prefix = "Ø" if value.startswith("Ø") else ""
        start = tuple(float(c) for c in ends[0])
        end = tuple(float(c) for c in ends[1])
        dims.append(Dimension(label=row["label"], start=start, end=end, prefix=prefix))
    return dims


def dimensions_from_spec(piece: str, module, shape: Shape) -> list[Dimension]:
    """Cotas críticas con ubicación 3D leídas del `spec_measures.py` de `piece`."""
    rows = spec.dimensions(piece, module, shape)["rows"]
    return dimensions_from_rows(rows)


def block_dimensions(block_shape: Shape, dims: list[Dimension]) -> list[Dimension]:
    """Filtra `dims` dejando solo las cotas cuyos dos extremos pertenecen a `block_shape`."""
    solids = block_shape.solids()

    def on_shape(point: tuple[float, float, float]) -> bool:
        vec = Vector(*point)
        return any(solid.is_inside(vec, 1e-2) for solid in solids)

    return [dim for dim in dims if on_shape(dim.start) and on_shape(dim.end)]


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


def render(
    part: Shape,
    out_dir: Path,
    *,
    projections: dict[str, tuple[list, list]] | None = None,
) -> list[Path]:
    """Dibuja las 4 vistas de `part` en out_dir y devuelve las rutas de los PNG."""
    out_dir.mkdir(parents=True, exist_ok=True)
    if projections is None:
        projections = _project_all(part)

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


def _text_size(draw: ImageDraw.ImageDraw, text: str, font) -> tuple[int, int]:
    x0, y0, x1, y1 = draw.textbbox((0, 0), text, font=font)
    return x1 - x0, y1 - y0


def _wrap_legend(items: list[str], max_width: int, draw, font) -> list[str]:
    lines: list[str] = []
    current = ""
    for item in items:
        candidate = item if not current else f"{current}   {item}"
        if current and _text_size(draw, candidate, font)[0] > max_width:
            lines.append(current)
            current = item
        else:
            current = candidate
    if current:
        lines.append(current)
    return lines


def _draw_pill(draw: ImageDraw.ImageDraw, cx: float, cy: float, text: str, font, color) -> None:
    """Texto centrado en (cx, cy) sobre un recuadro blanco para que no tape líneas."""
    w, h = _text_size(draw, text, font)
    pad_x, pad_y = 4 * SUPERSAMPLE, 2 * SUPERSAMPLE
    draw.rectangle(
        [cx - w / 2 - pad_x, cy - h / 2 - pad_y, cx + w / 2 + pad_x, cy + h / 2 + pad_y],
        fill=(255, 255, 255),
    )
    draw.text((cx, cy), text, fill=color, font=font, anchor="mm")


def _draw_arrow(draw: ImageDraw.ImageDraw, tip_x: float, tip_y: float, dx: float, dy: float, color):
    """Punta de flecha rellena apuntando hacia (tip_x, tip_y) desde (-dx, -dy)."""
    length = DIM_ARROW_LEN * SUPERSAMPLE
    half = DIM_ARROW_HALF * SUPERSAMPLE
    base_x = tip_x - dx * length
    base_y = tip_y - dy * length
    px, py = -dy * half, dx * half
    draw.polygon(
        [(tip_x, tip_y), (base_x + px, base_y + py), (base_x - px, base_y - py)],
        fill=color,
    )


def _draw_dim_h(
    draw: ImageDraw.ImageDraw,
    x0: float,
    x1: float,
    y_dim: float,
    y_anchor_0: float,
    y_anchor_1: float,
    text: str,
    font,
    color,
    ext_color,
    canvas_w: int,
    pad_outer: float,
) -> None:
    """Dibuja una cota horizontal entre x0 <= x1 a la altura y_dim."""
    s = SUPERSAMPLE
    line_w = DIM_LINE_WIDTH * s
    ext_w = max(1, s)
    gap = 6 * s
    over = 7 * s
    arrow_len = DIM_ARROW_LEN * s
    direction = 1 if y_dim >= max(y_anchor_0, y_anchor_1) else -1

    for x_a, y_a in ((x0, y_anchor_0), (x1, y_anchor_1)):
        y_start = y_a + (gap if y_dim >= y_a else -gap)
        y_end = y_dim + direction * over
        draw.line([(x_a, y_start), (x_a, y_end)], fill=ext_color, width=ext_w)

    label_w, _ = _text_size(draw, text, font)
    span = x1 - x0
    if span >= label_w + 2 * arrow_len + 10 * s:
        draw.line([(x0, y_dim), (x1, y_dim)], fill=color, width=line_w)
        _draw_arrow(draw, x0, y_dim, -1, 0, color)
        _draw_arrow(draw, x1, y_dim, 1, 0, color)
        _draw_pill(draw, (x0 + x1) / 2, y_dim, text, font, color)
    else:
        tail = arrow_len + 10 * s
        # Flechas exteriores apuntando hacia dentro y texto fuera hacia el lado con sitio.
        place_right = x1 + tail + 8 * s + label_w <= canvas_w - pad_outer
        if place_right:
            end_x = x1 + tail + 8 * s + label_w / 2
            line_end = x1 + tail + 8 * s + label_w
            draw.line([(x0 - tail, y_dim), (line_end, y_dim)], fill=color, width=line_w)
            _draw_arrow(draw, x0, y_dim, 1, 0, color)
            _draw_arrow(draw, x1, y_dim, -1, 0, color)
            _draw_pill(draw, end_x, y_dim, text, font, color)
        else:
            start_x = x0 - tail - 8 * s - label_w / 2
            line_start = x0 - tail - 8 * s - label_w
            draw.line([(line_start, y_dim), (x1 + tail, y_dim)], fill=color, width=line_w)
            _draw_arrow(draw, x0, y_dim, 1, 0, color)
            _draw_arrow(draw, x1, y_dim, -1, 0, color)
            _draw_pill(draw, start_x, y_dim, text, font, color)


def _draw_dim_v(
    draw: ImageDraw.ImageDraw,
    y_top: float,
    y_bot: float,
    x_dim: float,
    x_anchor_top: float,
    x_anchor_bot: float,
    text: str,
    font,
    color,
    ext_color,
) -> None:
    """Dibuja una cota vertical entre y_top <= y_bot en x = x_dim."""
    s = SUPERSAMPLE
    line_w = DIM_LINE_WIDTH * s
    ext_w = max(1, s)
    gap = 6 * s
    over = 7 * s
    arrow_len = DIM_ARROW_LEN * s
    direction = 1 if x_dim >= max(x_anchor_top, x_anchor_bot) else -1

    for x_a, y_a in ((x_anchor_top, y_top), (x_anchor_bot, y_bot)):
        x_start = x_a + (gap if x_dim >= x_a else -gap)
        x_end = x_dim + direction * over
        draw.line([(x_start, y_a), (x_end, y_a)], fill=ext_color, width=ext_w)

    _, label_h = _text_size(draw, text, font)
    span = y_bot - y_top
    if span >= label_h + 2 * arrow_len + 10 * s:
        draw.line([(x_dim, y_top), (x_dim, y_bot)], fill=color, width=line_w)
        _draw_arrow(draw, x_dim, y_top, 0, -1, color)
        _draw_arrow(draw, x_dim, y_bot, 0, 1, color)
        _draw_pill(draw, x_dim, (y_top + y_bot) / 2, text, font, color)
    else:
        tail = arrow_len + 10 * s
        label_cy = y_top - tail - label_h / 2
        draw.line(
            [(x_dim, y_top - tail - label_h), (x_dim, y_bot + tail)],
            fill=color,
            width=line_w,
        )
        _draw_arrow(draw, x_dim, y_top, 0, 1, color)
        _draw_arrow(draw, x_dim, y_bot, 0, -1, color)
        _draw_pill(draw, x_dim, label_cy, text, font, color)


def _collect_view_dims(
    view: str,
    center: Vector,
    u_min: float,
    u_max: float,
    v_min: float,
    v_max: float,
    dimensions: list[Dimension],
) -> tuple[list[dict], list[dict], list[str]]:
    """Proyecta `dimensions` en `view`, filtra las ortogonales y las numera."""
    if view == "iso":
        return [], [], []
    view_dir, right, true_up = _view_basis(view)
    h_specs: list[dict] = []
    v_specs: list[dict] = []
    legend: list[str] = []
    seen: set[tuple[str, float, float]] = set()
    overall_w = u_max - u_min
    overall_h = v_max - v_min

    for dim in dimensions:
        d3 = Vector(*dim.end) - Vector(*dim.start)
        length = d3.length
        if length < 1e-4 or abs(d3.normalized().dot(view_dir)) > 1e-3:
            continue
        p0 = Vector(*dim.start) - center
        p1 = Vector(*dim.end) - center
        u0, v0 = p0.dot(right), p0.dot(true_up)
        u1, v1 = p1.dot(right), p1.dot(true_up)

        if abs(v1 - v0) < 1e-3 and abs(u1 - u0) > 1e-3:
            a, b = (u0, u1) if u0 <= u1 else (u1, u0)
            anchor_a, anchor_b = ((u0, v0), (u1, v1)) if u0 <= u1 else ((u1, v1), (u0, v0))
            if abs((b - a) - overall_w) < 0.05 and abs(a - u_min) < 0.1 and abs(b - u_max) < 0.1:
                continue
            key = ("h", round(a, 1), round(b, 1))
            target = h_specs
        elif abs(u1 - u0) < 1e-3 and abs(v1 - v0) > 1e-3:
            a, b = (v0, v1) if v0 <= v1 else (v1, v0)
            anchor_a, anchor_b = ((u0, v0), (u1, v1)) if v0 <= v1 else ((u1, v1), (u0, v0))
            if abs((b - a) - overall_h) < 0.05 and abs(a - v_min) < 0.1 and abs(b - v_max) < 0.1:
                continue
            key = ("v", round(a, 1), round(b, 1))
            target = v_specs
        else:
            continue

        if key in seen:
            continue
        seen.add(key)
        index = len(legend) + 1
        val = f"{dim.prefix}{_fmt_mm(length)}"
        legend.append(f"[{index}] {dim.label} ({val} mm)")
        target.append(
            {
                "text": f"[{index}] {val}",
                "a": a,
                "b": b,
                "anchor_a": anchor_a,
                "anchor_b": anchor_b,
            }
        )
    return h_specs, v_specs, legend


def _pack_tracks(items: list[dict], axis: str, scale: float, draw, font) -> tuple[list[dict], int]:
    """Asigna cada cota a la pista más cercana sin solapes (más cortas dentro)."""
    s = SUPERSAMPLE
    arrow_len = DIM_ARROW_LEN * s
    tracks: list[list[tuple[float, float]]] = []
    placed: list[dict] = []

    for item in sorted(items, key=lambda entry: entry["b"] - entry["a"]):
        w, h = _text_size(draw, item["text"], font)
        if axis == "h":
            lo_px, hi_px = item["a"] * scale, item["b"] * scale
            fits = (hi_px - lo_px) >= w + 2 * arrow_len + 10 * s
            occ = (
                (lo_px + 1, hi_px - 1)
                if fits
                else (lo_px - arrow_len - 10 * s, hi_px + arrow_len + 14 * s + w)
            )
        else:
            # En píxeles Y apunta hacia abajo: b (arriba) -> -b*scale, a (abajo) -> -a*scale.
            lo_px, hi_px = -item["b"] * scale, -item["a"] * scale
            fits = (hi_px - lo_px) >= h + 2 * arrow_len + 10 * s
            occ = (
                (lo_px + 1, hi_px - 1)
                if fits
                else (lo_px - arrow_len - 14 * s - h, hi_px + arrow_len + 8 * s)
            )

        chosen = 0
        while chosen < len(tracks):
            if all(occ[1] <= prev[0] or occ[0] >= prev[1] for prev in tracks[chosen]):
                break
            chosen += 1
        if chosen == len(tracks):
            tracks.append([])
        tracks[chosen].append(occ)
        placed.append({**item, "track": chosen, "w": w, "h": h})
    return placed, len(tracks)


def _load_font(size: int):
    """Carga una fuente TrueType del sistema con glifos Unicode (Ø, ×, acentos)."""
    for name in (
        "segoeui.ttf",
        "arial.ttf",
        "DejaVuSans.ttf",
        "LiberationSans-Regular.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    ):
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            continue
    return ImageFont.load_default(size=size)


def render_dimensioned(
    part: Shape,
    out_dir: Path,
    *,
    dimensions: list[Dimension] | None = None,
    title: str = "",
    subtitle: str = "",
    projections: dict[str, tuple[list, list]] | None = None,
) -> list[Path]:
    """Dibuja las 4 vistas de `part` con cotas exteriores y cotas críticas del README."""
    out_dir.mkdir(parents=True, exist_ok=True)
    if projections is None:
        projections = _project_all(part)

    s = SUPERSAMPLE
    canvas = DIM_SIZE * s
    font_title = _load_font(16 * s)
    font_dim = _load_font(13 * s)
    font_meta = _load_font(12 * s)
    scratch = ImageDraw.Draw(Image.new("RGB", (64, 64), "white"))

    dim_h_sample = _text_size(scratch, "[1] 123.4", font_dim)[1]
    meta_line_h = _text_size(scratch, "Ag", font_meta)[1]
    pad_outer = 16 * s
    header_h = 34 * s
    overall_offset_b = 26 * s
    track_step_h = max(36 * s, dim_h_sample + 18 * s)
    first_top_offset = 26 * s

    bbox = part.bounding_box()
    center = bbox.center()
    bbox_size = bbox.size
    spec_list = dimensions or []

    view_info = {}
    for view, (visible, hidden) in projections.items():
        pts = [p for line in visible + hidden for p in line]
        xs, ys = [p[0] for p in pts], [p[1] for p in pts]
        u_min, u_max = min(xs), max(xs)
        v_min, v_max = min(ys), max(ys)
        h_specs, v_specs, legend = _collect_view_dims(
            view, center, u_min, u_max, v_min, v_max, spec_list
        )
        if view == "iso":
            footer = [
                f"Dimensiones máximas: {_fmt_mm(bbox_size.X)} × {_fmt_mm(bbox_size.Y)}"
                f" × {_fmt_mm(bbox_size.Z)} mm (X × Y × Z)"
            ]
            if subtitle:
                footer.append(subtitle)
        else:
            footer = _wrap_legend(legend, canvas - 2 * pad_outer, scratch, font_meta)
        view_info[view] = {
            "visible": visible,
            "hidden": hidden,
            "u_min": u_min,
            "u_max": u_max,
            "v_min": v_min,
            "v_max": v_max,
            "cx": (u_max + u_min) / 2,
            "cy": (v_max + v_min) / 2,
            "h_specs": h_specs,
            "v_specs": v_specs,
            "footer": footer,
        }

    def compute_layout(scale_guess: float) -> tuple[dict, float]:
        layouts = {}
        scales = []
        for view, info in view_info.items():
            footer_h = (
                len(info["footer"]) * (meta_line_h + 4 * s) + 12 * s
                if info["footer"]
                else 0
            )
            if view == "iso":
                ml = mr = pad_outer
                mt = header_h + pad_outer
                mb = footer_h + pad_outer
                placed_h, placed_v = [], []
            else:
                placed_h, n_top = _pack_tracks(
                    info["h_specs"], "h", scale_guess, scratch, font_dim
                )
                placed_v, n_left = _pack_tracks(
                    info["v_specs"], "v", scale_guess, scratch, font_dim
                )
                max_v_w = max((item["w"] for item in placed_v), default=0)
                track_step_v = max(46 * s, max_v_w + 18 * s)
                first_left_offset = max(28 * s, max_v_w / 2 + 16 * s)
                ml = (
                    pad_outer
                    if n_left == 0
                    else first_left_offset + (n_left - 1) * track_step_v + max_v_w / 2 + pad_outer
                )
                ov_v_text = _fmt_mm(info["v_max"] - info["v_min"])
                ov_v_w = _text_size(scratch, ov_v_text, font_dim)[0]
                ov_r_offset = max(26 * s, ov_v_w / 2 + 16 * s)
                mr = ov_r_offset + ov_v_w / 2 + pad_outer
                top_tracks_h = (
                    pad_outer
                    if n_top == 0
                    else first_top_offset
                    + (n_top - 1) * track_step_h
                    + dim_h_sample / 2
                    + pad_outer
                )
                mt = header_h + top_tracks_h
                mb = footer_h + pad_outer + overall_offset_b + dim_h_sample / 2 + 10 * s
                layouts[view] = {
                    "ml": ml,
                    "mr": mr,
                    "mt": mt,
                    "mb": mb,
                    "placed_h": placed_h,
                    "placed_v": placed_v,
                    "track_step_v": track_step_v,
                    "first_left_offset": first_left_offset,
                    "ov_r_offset": ov_r_offset,
                    "ov_v_text": ov_v_text,
                    "ov_h_text": _fmt_mm(info["u_max"] - info["u_min"]),
                }
            if view == "iso":
                layouts[view] = {"ml": ml, "mr": mr, "mt": mt, "mb": mb}
            avail_w = max(80 * s, canvas - ml - mr)
            avail_h = max(80 * s, canvas - mt - mb)
            part_w = max(info["u_max"] - info["u_min"], 1e-6)
            part_h = max(info["v_max"] - info["v_min"], 1e-6)
            scales.append(min(avail_w / part_w, avail_h / part_h))
        return layouts, min(scales)

    max_extent = max(
        max(i["u_max"] - i["u_min"], i["v_max"] - i["v_min"]) for i in view_info.values()
    )
    _, scale = compute_layout(canvas * 0.55 / max(max_extent, 1e-6))
    layouts, scale = compute_layout(scale)

    paths = []
    for view, info in view_info.items():
        lay = layouts[view]
        plot_cx = (lay["ml"] + canvas - lay["mr"]) / 2
        plot_cy = (lay["mt"] + canvas - lay["mb"]) / 2
        cx, cy = info["cx"], info["cy"]

        def to_px_pt(u: float, v: float, cx=cx, cy=cy, px=plot_cx, py=plot_cy):
            return (px + (u - cx) * scale, py - (v - cy) * scale)

        def to_px_line(line, cx=cx, cy=cy, px=plot_cx, py=plot_cy):
            return [(px + (x - cx) * scale, py - (y - cy) * scale) for x, y in line]

        image = Image.new("RGB", (canvas, canvas), "white")
        draw = ImageDraw.Draw(image)

        for line in info["hidden"]:
            _dashed(draw, to_px_line(line), fill=HIDDEN_COLOR, width=HIDDEN_WIDTH * s)
        for line in info["visible"]:
            draw.line(to_px_line(line), fill=(0, 0, 0), width=VISIBLE_WIDTH * s)

        if view != "iso":
            p_left, p_top = to_px_pt(info["u_min"], info["v_max"])
            p_right, p_bot = to_px_pt(info["u_max"], info["v_min"])
            # Cotas generales de la envolvente (azul): abajo y a la derecha.
            _draw_dim_h(
                draw,
                p_left,
                p_right,
                p_bot + overall_offset_b,
                p_bot,
                p_bot,
                lay["ov_h_text"],
                font_dim,
                DIM_OVERALL_COLOR,
                DIM_EXT_OVERALL,
                canvas,
                pad_outer,
            )
            _draw_dim_v(
                draw,
                p_top,
                p_bot,
                p_right + lay["ov_r_offset"],
                p_right,
                p_right,
                lay["ov_v_text"],
                font_dim,
                DIM_OVERALL_COLOR,
                DIM_EXT_OVERALL,
            )
            # Cotas críticas del README (carmesí): arriba y a la izquierda.
            for item in lay["placed_h"]:
                ax0, ay0 = to_px_pt(*item["anchor_a"])
                ax1, ay1 = to_px_pt(*item["anchor_b"])
                y_dim = p_top - first_top_offset - item["track"] * track_step_h
                _draw_dim_h(
                    draw,
                    ax0,
                    ax1,
                    y_dim,
                    ay0,
                    ay1,
                    item["text"],
                    font_dim,
                    DIM_SPEC_COLOR,
                    DIM_EXT_SPEC,
                    canvas,
                    pad_outer,
                )
            for item in lay["placed_v"]:
                ax_bot, ay_bot = to_px_pt(*item["anchor_a"])
                ax_top, ay_top = to_px_pt(*item["anchor_b"])
                x_dim = (
                    p_left
                    - lay["first_left_offset"]
                    - item["track"] * lay["track_step_v"]
                )
                _draw_dim_v(
                    draw,
                    ay_top,
                    ay_bot,
                    x_dim,
                    ax_top,
                    ax_bot,
                    item["text"],
                    font_dim,
                    DIM_SPEC_COLOR,
                    DIM_EXT_SPEC,
                )

        # Cabecera y leyenda al pie.
        view_title = VIEW_TITLES.get(view, view)
        header = f"{title} · {view_title}" if title else view_title
        draw.text(
            (pad_outer, pad_outer), header, fill=(27, 31, 36), font=font_title, anchor="lt"
        )
        draw.text(
            (canvas - pad_outer, pad_outer), "mm", fill=DIM_META_COLOR, font=font_meta, anchor="rt"
        )

        footer = info["footer"]
        if footer:
            y_text = canvas - pad_outer - len(footer) * (meta_line_h + 4 * s) + 4 * s
            for line in footer:
                draw.text(
                    (pad_outer, y_text), line, fill=DIM_META_COLOR, font=font_meta, anchor="lt"
                )
                y_text += meta_line_h + 4 * s

        path = out_dir / f"{view}.png"
        image.resize((DIM_SIZE, DIM_SIZE), Image.LANCZOS).save(path)
        paths.append(path)
    return paths


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("piece", help="carpeta de projects/, p. ej. calibration-fit")
    parser.add_argument("--script", help="script de la pieza si la carpeta tiene más de uno")
    parser.add_argument(
        "--out", type=Path, help="carpeta de salida (por defecto artifacts/renders/<pieza>/)"
    )
    parser.add_argument(
        "--dimensioned", action="store_true", help="genera la versión con cotas en dimensioned/"
    )
    parser.add_argument(
        "--blocks",
        action="store_true",
        help="en piezas multipieza, genera vistas acotadas de cada bloque en blocks/<bloque>/",
    )
    parser.add_argument(
        "--all", action="store_true", help="genera renders limpios, acotados y por bloques"
    )
    args = parser.parse_args()

    out_dir = args.out or RENDERS_DIR / args.piece
    want_clean = args.all or (not args.dimensioned and not args.blocks)
    want_dim = args.all or args.dimensioned
    want_blocks = args.all or args.blocks

    if want_clean and not want_dim and not want_blocks:
        for path in render(load_part(args.piece, args.script), out_dir):
            print(f"Render: {path}")
        return

    module = load_module(args.piece, args.script)
    shape = module.build()
    projections = _project_all(shape)

    if want_clean:
        for path in render(shape, out_dir, projections=projections):
            print(f"Render: {path}")

    blocks, _, _ = part_blocks(module)
    dims = dimensions_from_spec(args.piece, module, shape)
    subtitle = f"{len(blocks)} piezas: {', '.join(blocks)}" if len(blocks) > 1 else ""

    if want_dim:
        for path in render_dimensioned(
            shape,
            out_dir / "dimensioned",
            dimensions=dims,
            title=args.piece,
            subtitle=subtitle,
            projections=projections,
        ):
            print(f"Render (cotas): {path}")

    if want_blocks and len(blocks) > 1:
        for name, block_shape in blocks.items():
            for path in render_dimensioned(
                block_shape,
                out_dir / "blocks" / name,
                dimensions=block_dimensions(block_shape, dims),
                title=f"{args.piece} — {name}",
            ):
                print(f"Render ({name}): {path}")


if __name__ == "__main__":
    main()
