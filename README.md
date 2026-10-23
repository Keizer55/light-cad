# Light CAD

> Piezas pequeñas para impresión 3D diseñadas como código (Python + build123d), y un banco de
> pruebas para ver hasta dónde puede diseñarlas un LLM en lugar de hacerlas a mano en Fusion 360.

**Estado** (2026-10-23): base del repo y estructura del estándar montadas; empieza la fase 1
(verificación automática). El estado al día está en [docs/status.md](docs/status.md) y el plan
en [docs/roadmap.md](docs/roadmap.md).

---

## Qué es y por qué

Diseñar piezas sencillas en Fusion 360 es lento para lo que son: una caja, un soporte, un
adaptador. Escritas como código, las medidas son parámetros con nombre, las tolerancias de
impresión salen de un único fichero y una pieza se reajusta cambiando un número. Y el código es
justo lo que un LLM escribe bien: el objetivo es describir la pieza en una especificación, dejar
que Claude escriba el script, verlo, imprimirlo y medir si encaja. El repo guarda las piezas y
también la evidencia de cuánto funciona ese flujo.

## Quick start (PowerShell)

**Requisitos:** Python 3.11–3.14 (build123d 0.13 no admite 3.15 todavía).

```powershell
# 1. Clonar
git clone https://github.com/Keizer55/light-cad.git
cd light-cad

# 2. Instalar
py -3.14 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\pre-commit.exe install

# 3. Generar una pieza (STEP y STL en projects\example-box\exports\)
.\.venv\Scripts\python.exe projects\example-box\box.py

# 4. Comprobar que todas las piezas construyen
.\.venv\Scripts\python.exe -m pytest
```

No hay variables de entorno todavía (`.env.example` lo dice). Si PowerShell bloquea
`Activate.ps1` por la política de ejecución, usa `.\.venv\Scripts\python.exe` en lugar de `python`.

## Arquitectura

```
common/              utilidades compartidas
  export.py          exportación a STEP y STL (export_all)
  tolerances.py      tolerancias de impresión FDM: holguras, agujeros, paredes mínimas
projects/            una carpeta por pieza
  _template/         plantilla: README con la especificación + part.py
  example-box/
    box.py           script con build() y parámetros en mm
    exports/         STEP/STL generados (no se versionan)
tests/               cada pieza construye un sólido válido; common/ funciona
docs/                estado, roadmap, decisiones, probes
```

Un script de pieza define sus parámetros arriba, una función `build()` que devuelve el sólido y,
al ejecutarse, exporta con `common.export.export_all`. Los tests importan `build()` sin exportar.

**Visor**: la extensión de VS Code "OCP CAD Viewer" muestra la pieza con `from ocp_vscode import
show; show(part)`. El visor independiente en el navegador ya no viene en `ocp_vscode` 4.2 (pasó
al paquete `ocp_viewer`); montarlo es una tarea de la fase 1.

## Documentación

El índice, con cuándo leer cada documento, está en [docs/README.md](docs/README.md).

## Licencia

Privado: sin licencia de uso. Todos los derechos reservados.
