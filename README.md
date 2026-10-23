# light-cad

Proyectos de CAD como código (piezas para impresión 3D, entre otros) escritos
en Python con [build123d](https://github.com/gumyr/build123d).

## Estructura

```
common/            utilidades compartidas
  export.py        exportación a STEP y STL
  tolerances.py    tolerancias de impresión 3D (holguras, agujeros, paredes)
projects/          una subcarpeta por proyecto
  example-box/
    box.py         script de ejemplo
    exports/       STEP/STL generados (no se versionan)
```

## Puesta en marcha (PowerShell)

Requiere Python 3.11–3.14 (build123d 0.13 no admite 3.15 todavía).

```powershell
py -3.14 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

Opcionalmente, activa el venv para poder escribir solo `python`:

```powershell
.\.venv\Scripts\Activate.ps1
```

Si PowerShell bloquea el script de activación por la política de ejecución,
usa directamente `.\.venv\Scripts\python.exe` en lugar de `python`.

## Ejecutar un script

Desde la raíz del repo:

```powershell
python projects\example-box\box.py
```

Los archivos se generan en `projects\example-box\exports\`.

## Visor (opcional)

`ocp-vscode` muestra las piezas en 3D, en la extensión de VS Code
"OCP CAD Viewer" o en el navegador:

```powershell
python -m ocp_vscode
```

Después, desde un script o una consola de Python:

```python
from ocp_vscode import show
show(part)
```

## Reglas de los proyectos

- Cada proyecto vive en `projects\<proyecto>\` y se ejecuta con
  `python projects\<proyecto>\<script>.py`.
- Los parámetros de diseño van al principio del script, con nombre y la
  unidad (mm) indicada en un comentario.
- Las exportaciones van a `exports\` dentro del proyecto, usando
  `common.export.export_all`.
- Las holguras y compensaciones de impresión se toman de `common.tolerances`.
