# Light CAD

> Piezas pequeñas para impresión 3D diseñadas como código (Python + build123d), y un banco de
> pruebas para ver hasta dónde puede diseñarlas un LLM en lugar de hacerlas a mano en Fusion 360.

**Estado** (2026-10-25): fase 1 en curso (verificación automática). Claude ya puede ver las
piezas que diseña con `scripts/render.py` y el usuario, girarlas en el navegador con
`scripts/view.py`. El estado al día está en
[docs/status.md](docs/status.md) y el plan en [docs/roadmap.md](docs/roadmap.md).

¿Primera vez en este equipo? La instalación está al final: [Quick start](#quick-start-powershell).

---

## Qué es y por qué

Diseñar piezas sencillas en Fusion 360 es lento para lo que son: una caja, un soporte, un
adaptador. Escritas como código, las medidas son parámetros con nombre, las tolerancias de
impresión salen de un único fichero y una pieza se reajusta cambiando un número. Y el código es
justo lo que un LLM escribe bien: el objetivo es describir la pieza en una especificación, dejar
que Claude escriba el script, verlo, imprimirlo y medir si encaja. El repo guarda las piezas y
también la evidencia de cuánto funciona ese flujo.

## Cómo se trabaja

Tú pones la idea, las medidas y el calibre. Claude escribe el modelo, lo comprueba y lo corrige.
Una pieza está terminada cuando está impresa y medida, no cuando el modelo se ve bien.

### Dónde va cada cosa

Cada pieza es una carpeta, `projects/<pieza>/`. Todo lo que es *entrada* de la pieza (el dibujo,
las medidas) va en git; lo que se *genera* a partir de ella (STL, renders) no.

| Qué | Dónde | En git |
| --- | --- | --- |
| Boceto o foto principal | `projects/<pieza>/boceto.jpg` | sí (hasta ~2 MB) |
| Más fotos o capturas (el objeto con el que encaja, otra vista) | `projects/<pieza>/foto-<qué>.jpg` | sí |
| Especificación: función, medidas críticas, encajes | `projects/<pieza>/README.md` | sí |
| Script con los parámetros y `build()` | `projects/<pieza>/part.py` | sí |
| STL (laminador) y STEP (otro CAD) | `projects/<pieza>/exports/` | no |
| Renders que mira Claude (4 PNG) | `artifacts/renders/<pieza>/` | no |
| Medidas de la pieza impresa, con calibre | tabla "Impresiones" del README de la pieza | sí |
| Correcciones hechas con IA | tabla "Iteraciones con IA" del README de la pieza | sí |
| Datos de tu impresora (fase 2, por escribir) | `docs/printer.md` | sí |
| Tolerancias y holguras de impresión | `common/tolerances.py` | sí |
| Salida cruda de mediciones y logs de probes | `artifacts/` | no |

**Las imágenes.** Para que Claude la lea, basta con arrastrar el dibujo al chat (o pegarlo) y
decirle qué es. Para que además quede en el repo, cópiala tú a la carpeta de la pieza con ese
nombre (`boceto.jpg`) y dile la ruta: lo que pegas en el chat no siempre se puede volcar a un
fichero. Si pesa más de ~2 MB, redúcela antes: las imágenes están en git y un dibujo de pieza no
necesita más.

### El flujo, paso a paso

#### 1. Cuenta qué quieres, mejor con un dibujo

**Sí, puedes subir un dibujo.** Claude lee imágenes: un boceto a mano en papel, una foto del
objeto con el que tiene que encajar o una captura de otro programa. Un dibujo sirve mucho más
si lleva:

- **Cotas en mm** de lo que importa. Las que tienen que salir exactas, márcalas (con un círculo,
  por ejemplo): esas serán las medidas críticas.
- **Con qué encaja**: "aquí entra un tubo de Ø20 medido con calibre", "aquí va un tornillo M3".
  Mide el objeto real con el calibre; no te fíes de la medida nominal.
- **Qué cara apoya en la cama** de la impresora, si lo tienes claro.
- **Un objeto de referencia** en la foto (una regla) si no hay cotas, aunque así solo sirve para
  las proporciones.

Lo que falte en el dibujo, Claude lo pregunta. No inventa medidas críticas.

#### 2. Claude redacta la especificación y tú la confirmas

Claude copia `projects/_template/` a `projects/<pieza>/` y rellena el `README.md` a partir del
dibujo: función, tabla de medidas críticas con su tolerancia, encajes y forma de imprimirla.
**Revísala antes de que empiece a modelar**: es lo que luego se mide con el calibre, así que lo
que no esté ahí no se comprueba. El dibujo se queda en la carpeta como referencia.

#### 3. Claude modela, mira y se corrige

Claude escribe el script (`part.py`) con los parámetros arriba y después, sin que tengas que
abrir nada:

1. `pytest -k <pieza>`: comprueba que el modelo es un sólido válido.
2. `python scripts/render.py <pieza>`: genera 4 vistas PNG y las mira para comprobar que la forma
   es la que pide la especificación. Las aristas ocultas salen discontinuas, así se ve si un
   agujero es pasante.
3. Compara las medidas del modelo con la tabla de medidas críticas.

Si algo falla, lo corrige y repite. Cada corrección queda apuntada en la tabla "Iteraciones con
IA" del README de la pieza.

#### 4. Tú lo revisas y decides imprimir

Claude te enseña los renders y las medidas. Si quieres girarla en 3D, ábrela en el
[visor](#el-visor-3d):

```powershell
.\.venv\Scripts\python.exe scripts\view.py <pieza>
```

Para cambiar algo, pídelo con palabras ("el agujero 2 mm más a la izquierda") o con otro dibujo.

#### 5. Imprimir

```powershell
.\.venv\Scripts\python.exe projects\<pieza>\part.py
```

Deja el STL (para el laminador) y el STEP (para abrirlo en cualquier CAD) en
`projects\<pieza>\exports\`.

#### 6. Medir con calibre y cerrar

Mide las medidas críticas sobre la pieza impresa y pásale los números a Claude. Él los anota en
la tabla "Impresiones" del README de la pieza y corrige el modelo si algo no encaja. La pieza
está terminada cuando cumple todas sus medidas críticas.

> **Mientras no termine la fase 2, los encajes pueden fallar a la primera.** Las holguras de
> `common/tolerances.py` son valores de manual, todavía no calibrados con tu impresora. Si una
> pieza no encaja por poco, apunta cuánto: esa medida sirve para la calibración.

### Comandos del día a día

Desde la raíz del repo, en PowerShell. `<pieza>` es el nombre de la carpeta de `projects/`.

| Para | Comando |
| --- | --- |
| Generar STL y STEP | `.\.venv\Scripts\python.exe projects\<pieza>\part.py` |
| Ver la pieza en 4 PNG (lo que mira Claude) | `.\.venv\Scripts\python.exe scripts\render.py <pieza>` |
| Girarla en 3D en el navegador | `.\.venv\Scripts\python.exe scripts\view.py <pieza>` |
| Ver los bloques de una pieza separados (vista explosionada) | `.\.venv\Scripts\python.exe scripts\view.py <pieza> --explode` |
| Parar el visor | `.\.venv\Scripts\python.exe scripts\view.py --stop` |
| Comprobar que las piezas construyen | `.\.venv\Scripts\python.exe -m pytest` |
| Lint | `.\.venv\Scripts\ruff.exe check .` |

### El visor 3D

`python scripts/view.py <pieza>` envía la pieza al visor 3D del navegador, donde se gira
arrastrando. Arranca el servidor si nadie lo está escuchando y lo deja corriendo solo en
`http://127.0.0.1:3939` (nunca en `0.0.0.0`). Cada ejecución abre una pestaña nueva y manda la
pieza a esa, la más reciente: las pestañas viejas se quedan con lo que tenían y puedes cerrarlas.
`--no-open` evita abrir otra cuando ya tienes la página abierta, y `--stop` para el visor. En
Claude Code, `preview_start` con `.claude/launch.json` levanta el mismo visor en el panel de
vista previa.

**Piezas de varios bloques.** Si el script de la pieza define `assembly()` (un diccionario
`{nombre: sólido}` con cada bloque en su posición de montaje) y, opcionalmente, `VIEW_COLORS` y
`VIEW_ALPHAS`, el visor los enseña como objetos separados, cada uno con su color; el de PLA
translúcido, con transparencia. Con `--explode` se abre con la herramienta de explosión
activada: el control `E` de abajo a la derecha separa los bloques, y el botón de reproducir lo
anima. Hoy lo usa la lámpara (`projects/lamp-truncated-triangle/`).

Los dos usan `scripts/viewer_server.py`, que solo deja abrir el WebSocket a la página del propio
visor: `ocp_viewer` no comprueba el origen y cualquier web abierta en el navegador podría
escribir ficheros en disco mientras el visor corre. No lo sustituyas por
`python -m ocp_viewer`. También evita que la página dibuje el logo OCP encima de una pieza que
llegó antes de que terminara de cargar (en un navegador lento pasaba), y guarda la última pieza
enviada: cualquier pestaña que se abra o se reconecte después la recibe. El servidor de
`python -m ocp_vscode` ya no sirve para esto: desde
`ocp_vscode` 4.2 el visor del navegador vive en el paquete `ocp_viewer`. La extensión de VS Code
"OCP CAD Viewer" sigue sirviendo para mirar la pieza dentro del editor.

## Arquitectura

```
common/              utilidades compartidas
  export.py          exportación a STEP y STL (export_all)
  tolerances.py      tolerancias de impresión FDM: holguras, agujeros, paredes mínimas
  parts.py           carga el build() de una pieza de projects/ (load_part)
projects/            una carpeta por pieza
  _template/         plantilla: README con la especificación + part.py
  example-box/
    box.py           script con build() y parámetros en mm
    exports/         STEP/STL generados (no se versionan)
scripts/
  render.py          4 vistas PNG de una pieza, para que Claude la vea
  view.py            visor 3D en el navegador de una pieza (ocp_viewer)
  viewer_server.py   el servidor del visor, limitado a su propio origen y a localhost
  probes/            harness de cada probe
tests/               cada pieza construye un sólido válido; common/, el render y el visor funcionan
docs/                estado, roadmap, decisiones, probes
```

Un script de pieza define sus parámetros arriba, una función `build()` que devuelve el sólido y,
al ejecutarse, exporta con `common.export.export_all`. Los tests importan `build()` sin exportar.

## Documentación

El índice, con cuándo leer cada documento, está en [docs/README.md](docs/README.md).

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

## Licencia

Privado: sin licencia de uso. Todos los derechos reservados.
