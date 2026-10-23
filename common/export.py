"""Helpers de exportación a STEP y STL."""

from pathlib import Path

from build123d import Shape, export_step, export_stl

# Precisión de la malla STL (mm y radianes). Valores más pequeños dan
# curvas más suaves a cambio de archivos más grandes.
STL_TOLERANCE = 0.01  # mm, desviación lineal máxima de la malla
STL_ANGULAR_TOLERANCE = 0.1  # rad, desviación angular máxima de la malla


def exports_dir(script_file: str) -> Path:
    """Carpeta exports/ junto al script indicado (normalmente __file__)."""
    folder = Path(script_file).resolve().parent / "exports"
    folder.mkdir(exist_ok=True)
    return folder


def export_all(shape: Shape, script_file: str, name: str) -> list[Path]:
    """Exporta `shape` a exports/<name>.step y exports/<name>.stl.

    Devuelve las rutas de los archivos generados.
    """
    folder = exports_dir(script_file)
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
