"""Genera el sitio del catálogo web en artifacts/web/ (o la carpeta que se le diga).

Por cada pieza de projects/ exporta sus bloques a GLB, dibuja sus 4 renders y copia su
README (con las imágenes que enlaza), y exporta su STL/STEP para descargar. Además copia las
ilustraciones de artifacts/anatomy/ y los documentos de docs/. Todo el sitio queda autocontenido en
una sola carpeta, que después sirve scripts/serve_catalog.py con el http.server de la
stdlib atado a 127.0.0.1.

Ejecutar desde la raíz del repo:
    python scripts/build_catalog.py [--out artifacts/web] [--piece <pieza>]

Los colores y alfas de los bloques no se hornean en el GLB: van en manifest.json y los
aplica el navegador (eso da los toggles y el explode sin más trabajo).

Solo escribe en la carpeta de salida; para los tests eso es un tmp_path.
"""

import argparse
import json
import os
import re
import shutil
import sys
from concurrent.futures import ProcessPoolExecutor
from dataclasses import asdict
from datetime import date
from pathlib import Path

# Permite importar light_cad/ al ejecutar el script directamente.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from light_cad import spec
from light_cad.bambu import load_overrides
from light_cad.export import export_glb, export_to
from light_cad.parts import (
    ROOT,
    cache_builders,
    discover_params,
    load_module,
    part_blocks,
    piece_ids,
)
from light_cad.plate import BED_X, BED_Y, BED_Z, print_shapes
from light_cad.printfacts import block_facts
from light_cad.projects import list_projects, read_piece_meta, read_variant
from light_cad.validation import validation_state
from light_cad.versions import VERSIONS_DIR, list_versions, record_snapshot
from scripts.render import (
    _project_all,
    block_dimensions,
    dimensions_from_rows,
    render,
    render_dimensioned,
)

WEB_SRC = ROOT / "web"
ANATOMY_SRC = ROOT / "artifacts" / "anatomy"
DOCS_SRC = ROOT / "docs"
PROJECTS_DIR = ROOT / "projects"

# Extensiones que un README puede enlazar como imagen y que se copian al lado del HTML.
IMAGE_SUFFIXES = {".jpg", ".jpeg", ".png", ".gif", ".webp", ".avif", ".svg"}


def _readme_meta(readme: Path) -> dict:
    """Título, descripción y estado de un README de pieza (o vacíos si no hay)."""
    if not readme.is_file():
        return {"title": "", "description": "", "status": ""}
    lines = readme.read_text(encoding="utf-8").splitlines()
    title = description = status = ""
    quote = []
    in_quote = False
    quoted = False
    for line in lines:
        if not title and line.startswith("# "):
            title = line[2:].strip()
            continue
        if line.startswith(">"):
            if quoted:
                continue  # only the first block is the description (a draft keeps the request)
            quote.append(line.lstrip("> ").strip())
            in_quote = True
            continue
        if in_quote and line.strip() and not line.startswith(">"):
            in_quote = False
            quoted = True
        match = re.match(r"\|\s*\*\*(?:Estado|Status)\*\*\s*\|\s*(.*?)\s*\|", line)
        if match:
            status = match.group(1)
    description = " ".join(part for part in quote if part)
    return {"title": title, "description": description, "status": status}


def _readme_assets(readme: Path) -> list[Path]:
    """Los ficheros de imagen que el README enlaza con una ruta relativa."""
    if not readme.is_file():
        return []
    targets = re.findall(r"\]\(([^)\s]+)\)", readme.read_text(encoding="utf-8"))
    assets = []
    for target in targets:
        if target.startswith(("http://", "https://", "#")):
            continue
        path = (readme.parent / target.split("#")[0]).resolve()
        if path.is_file() and path.suffix.lower() in IMAGE_SUFFIXES:
            assets.append(path)
    return assets


def _copy_readme(readme: Path, dest: Path) -> None:
    """Copia `readme` a `dest` junto a las imágenes que enlaza.

    Conserva la subcarpeta de cada imagen: aplanar por nombre silenciaría la
    colisión de dos ficheros homónimos en carpetas distintas y el enlace del
    markdown `](sub/imagen.jpg)` dejaría de resolver.
    """
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(readme, dest)
    for asset in _readme_assets(readme):
        try:
            relative = asset.relative_to(readme.parent)
        except ValueError:
            continue  # el README enlaza fuera de su carpeta: no se copia
        target = dest.parent / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(asset, target)


def print_panel(piece: str, module, readme_text: str, piece_dir: Path = PROJECTS_DIR) -> dict:
    """What the print panel shows: geometry facts, print.json, and the README print tables.

    The facts are `light_cad.printfacts.piece_facts` computed on the already loaded module, so the
    piece is not imported twice. A failure in one part becomes {"error": ...} and the build
    goes on.
    """
    try:
        facts = {
            "piece": piece,
            "bed": {"x_mm": BED_X, "y_mm": BED_Y, "z_mm": BED_Z},
            "blocks": [asdict(block_facts(n, s)) for n, s in print_shapes(module, piece).items()],
        }
    except Exception as error:  # a facts failure must not stop the catalog
        facts = {"error": f"{type(error).__name__}: {error}"[:300]}
    variant = read_variant(piece, projects_dir=piece_dir)
    settings_path = piece_dir / piece / "print.json"
    if not settings_path.is_file() and variant is not None:
        settings_path = piece_dir / variant["template"] / "print.json"
    try:
        settings = load_overrides(settings_path)
    except ValueError as error:
        settings = {"error": str(error)[:300]}
    return {
        "facts": facts,
        "settings": settings,
        "issues": spec.print_issues(readme_text),
        "slicer_table": spec.slicer_table(readme_text),
    }


def build_piece(
    piece: str,
    out: Path,
    versions_dir: Path | None = None,
    snapshot: bool = True,
    projects_dir: Path = PROJECTS_DIR,
) -> dict:
    """GLB por bloque, renders y README de una pieza; devuelve su entrada del manifiesto."""
    module = cache_builders(load_module(piece, projects_dir=projects_dir))
    if not hasattr(module, "build"):
        raise SystemExit(f"{piece} no define build()")

    piece_meta = read_piece_meta(piece, projects_dir=projects_dir)
    variant = read_variant(piece, projects_dir=projects_dir)
    leaf = piece.split("/")[-1]
    project = piece.split("/")[0] if "/" in piece else None

    blocks, colors, alphas = part_blocks(module)
    shape = module.build()

    assets = out / "assets" / piece
    block_entries = []
    for name, block_shape in blocks.items():
        glb = export_glb(block_shape, assets / f"{name}.glb")
        block_entries.append(
            {
                "name": name,
                "glb": glb.relative_to(out).as_posix(),
                "color": colors.get(name),
                "alpha": alphas.get(name, 1.0),
            }
        )

    piece_dir = projects_dir / piece
    readme = piece_dir / "README.md"
    if not readme.is_file() and variant is not None:
        fallback_readme = projects_dir / variant["template"] / "README.md"
        if fallback_readme.is_file():
            readme = fallback_readme
    meta = _readme_meta(readme)
    readme_out = out / "parts" / piece / "README.md"
    if readme.is_file():
        _copy_readme(readme, readme_out)

    readme_text = readme.read_text(encoding="utf-8") if readme.is_file() else ""
    spec_root = projects_dir.parent if projects_dir.name == "projects" else ROOT
    dimensions = spec.dimensions(piece, module, shape, root=spec_root)
    if dimensions["error"]:
        print(f"Aviso: {piece}: {dimensions['error']}")

    projections = _project_all(shape)
    renders = [
        path.relative_to(out).as_posix()
        for path in render(shape, assets, projections=projections)
    ]
    spec_dims = dimensions_from_rows(dimensions["rows"])
    title = piece_meta["name"] or meta["title"] or leaf
    subtitle = f"{len(blocks)} piezas: {', '.join(blocks)}" if len(blocks) > 1 else ""
    renders_dimensioned = [
        path.relative_to(out).as_posix()
        for path in render_dimensioned(
            shape,
            assets / "dimensioned",
            dimensions=spec_dims,
            title=title,
            subtitle=subtitle,
            projections=projections,
        )
    ]

    block_renders = []
    if len(blocks) > 1:
        for name, block_shape in blocks.items():
            b_proj = _project_all(block_shape)
            b_size = block_shape.bounding_box().size
            b_dir = assets / "blocks" / name
            b_clean = [
                path.relative_to(out).as_posix()
                for path in render(block_shape, b_dir, projections=b_proj)
            ]
            b_dim = [
                path.relative_to(out).as_posix()
                for path in render_dimensioned(
                    block_shape,
                    b_dir / "dimensioned",
                    dimensions=block_dimensions(block_shape, spec_dims),
                    title=f"{title} — {name}",
                    projections=b_proj,
                )
            ]
            block_renders.append(
                {
                    "name": name,
                    "size_mm": [round(b_size.X, 2), round(b_size.Y, 2), round(b_size.Z, 2)],
                    "renders": b_clean,
                    "renders_dimensioned": b_dim,
                }
            )

    # STL y STEP del mismo sólido que se ve en el visor, exportados aquí: los de
    # projects/<pieza>/exports/ pueden no existir o ser de una versión anterior del script.
    downloads = [
        {
            "name": path.name,
            "path": path.relative_to(out).as_posix(),
            "bytes": path.stat().st_size,
        }
        for path in sorted(export_to(shape, out / "exports" / piece, leaf))
    ]

    # Las mismas imágenes que _copy_readme copia (dentro de la carpeta de la pieza),
    # en el orden del README y sin repetir ninguna.
    references = []
    seen = set()
    for asset in _readme_assets(readme):
        try:
            relative = asset.relative_to(readme.parent)
        except ValueError:
            continue  # el README enlaza fuera de su carpeta: no se copia
        name = relative.as_posix()
        if name in seen:
            continue
        seen.add(name)
        references.append({"path": f"parts/{piece}/{name}", "name": name})

    versions_count = 0
    validation = None
    if versions_dir is not None:
        # Cheap state for the grid badge: fingerprint vs last validated, no build.
        try:
            validation = validation_state(
                piece, projects_dir=projects_dir, versions_dir=versions_dir
            )["state"]
        except Exception:  # a badge must never break the catalog build
            validation = None
        if snapshot:
            record_snapshot(
                piece,
                source="catalog",
                projects_dir=projects_dir,
                versions_dir=versions_dir,
            )
        versions_count = len(
            list_versions(piece, versions_dir=versions_dir, projects_dir=projects_dir)
        )

    return {
        "id": piece,
        "title": title,
        "description": meta["description"],
        "status": meta["status"],
        "project": project,
        "template": piece_meta["template"],
        "locked": bool(piece_meta["locked"]),
        "notes": piece_meta["notes"],
        "saved_params": piece_meta["parameters"],
        "is_variant": bool(piece_meta["is_variant"]),
        "script": Path(module.__file__).name,
        "versions_count": versions_count,
        "validation": validation,
        "params": [
            {
                "name": param.name,
                "default": param.default,
                "unit": param.unit,
                "description": param.description,
                "integer": param.integer,
                "min": param.minimum,
                "max": param.maximum,
                "type": param.kind,
                "step": param.step,
                "choices": list(param.choices) if param.choices is not None else None,
                "group": param.group,
                "bounds_declared": param.bounds_declared,
                "schema_declared": param.schema_declared,
            }
            for param in discover_params(piece, projects_dir=projects_dir)
        ],
        "dimensions": dimensions,
        "prints": spec.print_log(readme_text),
        "print": print_panel(piece, module, readme_text, piece_dir=projects_dir),
        "blocks": block_entries,
        "renders": renders,
        "renders_dimensioned": renders_dimensioned,
        "block_renders": block_renders,
        "thumbnail": renders[0] if renders else None,
        "references": references,
        "readme": (readme_out.relative_to(out).as_posix()) if readme.is_file() else None,
        "downloads": downloads,
    }


def build_anatomy(out: Path) -> list[dict]:
    """Copia las ilustraciones HTML de artifacts/anatomy/ y devuelve su entrada."""
    entries = []
    if not ANATOMY_SRC.is_dir():
        return entries
    for folder in sorted(path for path in ANATOMY_SRC.iterdir() if path.is_dir()):
        htmls = sorted(folder.glob("*.html"))
        if not htmls:
            continue
        for html in htmls:
            target = out / "anatomy" / folder.name / html.name
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(html, target)
            entries.append(
                {
                    "piece": folder.name,
                    "name": html.stem,
                    "html": target.relative_to(out).as_posix(),
                    "bytes": html.stat().st_size,
                }
            )
    return entries


def _doc_title(path: Path) -> str:
    """Primer título real del documento: salta el front matter YAML si lo hay."""
    lines = path.read_text(encoding="utf-8").splitlines()
    if lines and lines[0].strip() == "---":
        for index, line in enumerate(lines[1:], start=1):
            if line.strip() == "---":
                lines = lines[index + 1 :]
                break
    for line in lines:
        if line.startswith("# "):
            return line[2:].strip()
    return path.stem


def build_docs(out: Path) -> list[dict]:
    """Copia docs/ y docs/probes/ a out/docs/ y describe cada documento."""
    entries = []
    for source, prefix in ((DOCS_SRC, "docs"), (DOCS_SRC / "probes", "docs/probes")):
        if not source.is_dir():
            continue
        for path in sorted(source.glob("*.md")):
            target = out / prefix / path.name
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(path, target)
            doc_id = path.stem if prefix == "docs" else f"probes/{path.stem}"
            entries.append(
                {
                    "id": doc_id,
                    "title": _doc_title(path),
                    "path": target.relative_to(out).as_posix(),
                    "group": "probes" if prefix.endswith("probes") else "docs",
                }
            )
    return entries


def rebuild_piece_in_site(
    piece: str,
    out: Path,
    versions_dir: Path | None = None,
    snapshot: bool = False,
    projects_dir: Path = PROJECTS_DIR,
) -> dict:
    """Rebuild one piece in an existing site `out` and update its entry in manifest.json."""
    entry = build_piece(
        piece, out, versions_dir=versions_dir, snapshot=snapshot, projects_dir=projects_dir
    )
    manifest_path = out / "manifest.json"
    if manifest_path.is_file():
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    else:
        manifest = {
            "generated": date.today().isoformat(),
            "projects": [],
            "pieces": [],
            "illustrations": [],
            "docs": [],
        }
    pieces = [item for item in manifest.get("pieces", []) if item.get("id") != piece]
    pieces.append(entry)
    pieces.sort(key=lambda item: item.get("id", ""))
    manifest["pieces"] = pieces
    manifest["projects"] = list_projects(projects_dir=projects_dir)
    manifest["generated"] = date.today().isoformat()
    tmp_path = manifest_path.with_name("manifest.json.tmp")
    tmp_path.write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    os.replace(tmp_path, manifest_path)
    return entry


def build_catalog(
    out: Path,
    piece: str | None = None,
    workers: int | None = None,
    versions_dir: Path | None = None,
    snapshot: bool = True,
    projects_dir: Path = PROJECTS_DIR,
) -> dict:
    """Construye el catálogo completo en `out` y devuelve su manifiesto."""
    if not WEB_SRC.is_dir():
        raise SystemExit(f"Falta la fuente del front-end: {WEB_SRC}")
    out.mkdir(parents=True, exist_ok=True)
    shutil.copytree(WEB_SRC, out, dirs_exist_ok=True)

    wanted = [piece] if piece else piece_ids(projects_dir=projects_dir)
    max_workers = (
        workers if workers is not None else min(len(wanted), os.cpu_count() or 1, 6)
    )
    if len(wanted) > 1 and max_workers > 1:
        # Import via package path so Windows `spawn` can pickle the worker even when
        # build_catalog.py was loaded as __main__ or via importlib spec_from_file_location.
        from scripts.build_catalog import build_piece as worker_build_piece

        with ProcessPoolExecutor(max_workers=max_workers) as pool:
            futures = [
                pool.submit(worker_build_piece, name, out, versions_dir, snapshot, projects_dir)
                for name in wanted
            ]
            entries = [future.result() for future in futures]
    else:
        entries = [
            build_piece(name, out, versions_dir=versions_dir, snapshot=snapshot, projects_dir=projects_dir)
            for name in wanted
        ]
    anatomy = build_anatomy(out)
    docs = build_docs(out)

    manifest = {
        "generated": date.today().isoformat(),
        "projects": list_projects(projects_dir=projects_dir),
        "pieces": entries,
        "illustrations": anatomy,
        "docs": docs,
    }
    (out / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    return manifest


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--out",
        type=Path,
        default=ROOT / "artifacts" / "web",
        help="carpeta de salida (por defecto artifacts/web/)",
    )
    parser.add_argument("--piece", help="construir solo esa pieza de projects/")
    parser.add_argument(
        "--workers",
        type=int,
        default=None,
        help="procesos en paralelo (por defecto automático; 1 = en serie)",
    )
    parser.add_argument(
        "--update-piece",
        help="reconstruir una sola pieza y actualizar manifest.json sin regenerar todo",
    )
    parser.add_argument(
        "--no-snapshot",
        action="store_true",
        help="no guardar snapshots locales en artifacts/versions/",
    )
    args = parser.parse_args()

    vdir = None if args.no_snapshot else VERSIONS_DIR
    if args.update_piece:
        entry = rebuild_piece_in_site(
            args.update_piece,
            args.out.resolve(),
            versions_dir=vdir,
            snapshot=not args.no_snapshot,
        )
        print(f"Pieza actualizada: {entry['id']} ({len(entry['blocks'])} bloques)")
        return

    manifest = build_catalog(
        args.out.resolve(),
        args.piece,
        workers=args.workers,
        versions_dir=vdir,
        snapshot=not args.no_snapshot,
    )
    for entry in manifest["pieces"]:
        print(f"Pieza: {entry['id']} ({len(entry['blocks'])} bloques)")
    print(
        f"Catálogo: {args.out.resolve()} "
        f"({len(manifest['pieces'])} piezas, {len(manifest['docs'])} documentos)"
    )


if __name__ == "__main__":
    main()
