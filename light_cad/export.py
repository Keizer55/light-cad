"""Helpers de exportación a STEP, STL y glTF."""

from pathlib import Path

from build123d import Location, Matrix, Shape, export_gltf, export_step, export_stl

# Precisión de la malla STL (mm y radianes). Valores más pequeños dan
# curvas más suaves a cambio de archivos más grandes.
STL_TOLERANCE = 0.01  # mm, desviación lineal máxima de la malla
STL_ANGULAR_TOLERANCE = 0.1  # rad, desviación angular máxima de la malla

# Misma malla que el STL (decisión 2026-10-23): el GLB es para mirar en el
# navegador, no para fabricar, así que basta con igualar lo ya decidido.
GLB_TOLERANCE = 0.01  # mm, desviación lineal máxima de la malla
GLB_ANGULAR_TOLERANCE = 0.1  # rad, desviación angular máxima de la malla


def exports_dir(script_file: str) -> Path:
    """Carpeta exports/ junto al script indicado (normalmente __file__)."""
    folder = Path(script_file).resolve().parent / "exports"
    folder.mkdir(exist_ok=True)
    return folder


def _maybe_snapshot_export(script_file: str) -> None:
    """Record a local snapshot when exporting a part under projects/<piece>/."""
    script_path = Path(script_file).resolve()
    projects_dir = Path(__file__).resolve().parents[1] / "projects"
    if (
        script_path.is_file()
        and script_path.parent.parent == projects_dir
        and not script_path.parent.name.startswith(("_", "."))
    ):
        from light_cad.versions import record_snapshot

        result = record_snapshot(script_path.parent.name, source="export")
        if result["created"]:
            print(f"Snapshot saved: {result['id']}")


def export_all(shape: Shape, script_file: str, name: str) -> list[Path]:
    """Exporta `shape` a exports/<name>.step y exports/<name>.stl.

    Devuelve las rutas de los archivos generados.
    """
    paths = export_to(shape, exports_dir(script_file), name)
    _maybe_snapshot_export(script_file)
    return paths


def export_to(shape: Shape, folder: Path, name: str) -> list[Path]:
    """Exporta `shape` a <folder>/<name>.step y <folder>/<name>.stl (el catálogo usa su carpeta)."""
    folder.mkdir(parents=True, exist_ok=True)
    step_path = folder / f"{name}.step"
    stl_path = folder / f"{name}.stl"

    if not export_step(shape, step_path):
        raise RuntimeError(f"No se pudo exportar {step_path}")
    if not export_stl(
        shape,
        stl_path,
        tolerance=STL_TOLERANCE,
        angular_tolerance=STL_ANGULAR_TOLERANCE,
    ):
        raise RuntimeError(f"No se pudo exportar {stl_path}")

    for path in (step_path, stl_path):
        print(f"Exportado: {path}")
    return [step_path, stl_path]


def bake_location(shape: Shape) -> Shape:
    """Hornea la localización de `shape` en su geometría (raíz en identidad).

    Hace falta para glTF: OCP escribe la traslación de la localización de CAD sin
    rotarla al marco glTF (Y arriba), pero la especificación aplica T*R, así que un
    lector por especificación (three.js) la traslada tras la rotación Z-up→Y-up y el
    desplazamiento sale horizontal en vez de vertical. Medido el 2026-10-26 con la
    lámpara: `middle` quedaba en z +38 en vez de y +38. `transform_shape` no sirve:
    compone la matriz con la localización en vez de hornearla.
    """
    location = shape.location
    if location.wrapped.IsIdentity():
        return shape
    transform = Matrix(location.wrapped.Transformation())
    return shape.transform_geometry(transform).located(Location())


def export_glb(shape: Shape, path: Path) -> Path:
    """Exporta `shape` a `path` como glTF binario (.glb), para el catálogo web.

    La localización se hornea (véase `bake_location`). El color no se hornea aquí:
    el catálogo pinta cada bloque con los `VIEW_COLORS`/`VIEW_ALPHAS` de la pieza
    desde su manifiesto.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    ok = export_gltf(
        bake_location(shape),
        path,
        binary=True,
        linear_deflection=GLB_TOLERANCE,
        angular_deflection=GLB_ANGULAR_TOLERANCE,
    )
    if not ok:
        raise RuntimeError(f"No se pudo exportar {path}")
    print(f"Exportado: {path}")
    return path
