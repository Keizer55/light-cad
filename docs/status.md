# Estado

> **2026-11-04** · **Fase 2 en curso**: fase 1 cerrada desde el 2026-10-30. Lo que se puede hacer
> sin impresora está hecho: las tres probetas (`projects/calibration-holes/`,
> `calibration-clearance/` y `calibration-walls/`), el criterio del probe
> [`fit-calibration`](probes/fit-calibration.md) con valores concretos escrito antes de medir y
> la ficha de la impresora con los datos del usuario. **Falta imprimir y medir**: 3 impresiones de
> cada probeta con PLA y, aparte, con PETG. Ninguna tolerancia ha cambiado. Ya existe
> `projects/calibration-fit/` (agujeros de eje de 1.0 a 2.0 mm), impresa el 2026-11-01: el eje de
> 1.4 mm encajó mejor en el agujero de 1.7 mm, y la rueda del Lotus 11 lo usa. Es un dato, no una
> decisión. El plan completo, en [roadmap.md](roadmap.md).

La única fuente de estado del proyecto. El README enlaza aquí y no lo repite. Se actualiza en el
mismo commit que cierra o abre un hito.

## Hitos

| | Hito | Cerrado | Cómo se verificó |
| --- | --- | --- | --- |
| ✅ | Fase 0 — Base del repo: build123d, `common/`, `example-box` | 2026-10-23 | `python projects\example-box\box.py` genera STEP y STL (commit `2ef32a3`) |
| ✅ | Fase 1 — Estándar y verificación automática | 2026-10-30 | Estructura del estándar (2026-10-23); `pytest` 8 passed, `ruff check .` limpio y pre-commit instalado (2026-10-24). Historial sin secretos y `/security-audit` sin hallazgos abiertos (2026-10-24). Render para el agente (2026-10-24). Visor en el navegador (2026-10-25). Catálogo web local (2026-10-26). Helper de medidas críticas `common/measure.py` (2026-10-30): `pytest` en verde con todas las piezas, render, visor, catálogo y medidas |
| 🚧 | Fase 2 — Calibrar mi impresora | | En curso desde 2026-11-04: probetas modeladas y criterio escrito; faltan impresiones y medidas con calibre |
| 🔲 | Fase 3 — Primera pieza útil diseñada con IA | | |
| 🔲 | Fase 4 — Comparar enfoques de IA para CAD | | |
| 🔲 | Fase 5 — Librería común y catálogo | | |

`✅` hecho · `🚧` en curso · `🔲` pendiente

## Abierto

Lo siguiente que toca, por orden. Cada línea se puede empezar mañana. `👤` = necesita al usuario.

**Fase 1**

1. ✅ 2026-10-24 · Dependencias de desarrollo instaladas; `pytest` (8 passed) y `ruff check .` en
   verde sin cambios; `pre-commit install` hecho y `pre-commit run --all-files` pasa.
2. ✅ 2026-10-24 · Historial escaneado con gitleaks (el binario que instala pre-commit): 0 hallazgos
   en 3 commits.
3. ✅ 2026-10-24 · `/security-audit light-cad`: 0 altas, 0 medias, 2 bajas, las dos corregidas el
   mismo día (pytest 9.0.3; el hook de `.env` ya bloquea `.env.local` y demás variantes).
4. ✅ 2026-10-24 · Probe [`agent-render`](probes/agent-render.md): se adopta aristas proyectadas +
   Pillow. Empata con pyvista (15/15 rasgos en evaluación ciega) y no añade dependencias.
5. ✅ 2026-10-24 · `scripts/render.py <pieza>` deja 4 PNG en `artifacts/renders/<pieza>/`. Los de
   `example-box` son idénticos píxel a píxel a los del método A del probe, que el agente ciego
   describió bien (agujero centrado, chaflán en todas las aristas). Test en `tests/test_render.py`.
6. ✅ 2026-10-25 · Visor: `ocp_viewer==1.2.0` fijado en `requirements.txt`, `.claude/launch.json`
   para `preview_start` y `scripts/view.py <pieza>` (con `load_part` extraído a `common/parts.py`).
   Verificado con un navegador real (Chrome headless por CDP, capturas en `artifacts/verify/`):
   `example-box` se ve con el agujero centrado y el chaflán en las aristas, y un arrastre cambia
   el 11,6 % de los píxeles (gira); sin página abierta reintenta 5 veces y sale con error. El
   comando de `launch.json` sirve `/viewer` con 200 en `127.0.0.1:3939` y el servidor escucha solo
   en esa dirección; el propio panel de `preview_start` no se pudo ejecutar desde aquí.
   `/security-review` (2026-10-25) encontró que `ocp_viewer` no comprueba el origen del WebSocket y deja a cualquier cliente escribir un fichero en la ruta que quiera (mensaje `screenshot`): una web abierta en el navegador podía escribir en disco con el visor corriendo. Mitigado con `scripts/viewer_server.py` (solo el origen propio y localhost; ver decisions.md), que usan `view.py` y `launch.json`; `tests/test_viewer_server.py` lo comprueba con el servidor real y la prueba de concepto ya no escribe nada. `view.py --stop` solo termina el pid si sigue siendo el visor.
7. ✅ 2026-10-26 · **Catálogo web local**: `scripts/build_catalog.py` genera `artifacts/web/`
   (GLB por bloque con `bake_location`, 4 renders, READMEs, anatomías y `docs/` a HTML en
   cliente) y `scripts/serve_catalog.py` lo sirve en `127.0.0.1:3940` con el `http.server` de
   la stdlib. SPA en `web/` (three.js y marked vendored con sus licencias): rejilla de piezas,
   ficha con visor 3D (toggles de bloque, explode, descargas STL/STEP), ilustraciones anatomy
   en iframe con `sandbox` y documentos navegables. Verificado con navegador real (Chrome
   headless por CDP, 13 comprobaciones y capturas en `artifacts/verify/catalog/`); test de
   regresión del apilado GLB (`test_glb_blocks_land_where_cad_says`) por el bug de localización
   de OCP. Decisiones en [decisions.md](decisions.md).
8. ✅ 2026-10-30 · `common/measure.py`: medidas exactas sobre el sólido (`size`, `thickness`,
   `gap`, `holes`, `hole_at`) para afirmar las medidas críticas desde el test de cada pieza. Lo
   usan `example-box` (caja, agujero pasante, pared junto al agujero) y la lámpara (agujero de la
   placa, grosor de pared, placa y techo, holgura de 0,1 y reborde de 1,2 en las dos juntas).
   `tests/test_measure.py` lo prueba sobre geometría conocida.
9. ✅ 2026-10-30 · Fase 1 cerrada: todo el criterio de cierre del roadmap está verificado.

**Preparar fase 2 y 3**

10. 🚧 2026-11-04 · `docs/printer.md`: Bambu Lab A1 con 256 mm, boquilla de 0,4 (valores de
    fábrica) y, dados por el usuario el 2026-11-04, Bambu Studio y los materiales PLA o PETG (PETG
    con fila propia). 👤 Faltan cuál está cargado, marca y color del filamento, placa, perfil de
    impresión, versión del laminador y confirmar la boquilla instalada.
11. ✅ 2026-11-04 · Probetas de la fase 2 modeladas y con test (medidas con `common/measure.py`):
    `projects/calibration-holes/` (agujeros 2 a 10 mm, verticales y horizontales),
    `projects/calibration-clearance/` (9 pares pin-alojamiento, 0.10 a 0.50 mm por lado) y
    `projects/calibration-walls/` (paredes y nervios de 0.4 a 2 mm); el criterio del probe
    [`fit-calibration`](probes/fit-calibration.md) escrito con los valores concretos antes de
    imprimir. `projects/calibration-fit/` no se tocó (ver [decisions.md](decisions.md)).
11b. 👤 Imprimir y medir con calibre, según el probe: las tres probetas en un mismo trabajo, 3
    veces, con PLA (la pasada de PETG, aparte). Rellenar la hoja de resultados del probe y el
    registro de impresión del README de cada probeta. Con los números, actualizar
    `common/tolerances.py` citando el probe, y después diseñar la pieza de verificación (pin con
    `CLEARANCE_SLIDE` y agujero M3) que cierra la fase 2.
12. 👤 Lista de 1–3 piezas reales para la fase 3, con lo que tienen que encajar.
13. ✅ 2026-10-27 · `/security-review` sobre el catálogo (dependencias JS nuevas en `web/vendor/`):
    sin hallazgos. Los dos seguimientos quedaron cerrados el 2026-10-27: `web/vendor/` está
    verificado contra `npm pack` con SHA-256 y comando en `web/vendor/SOURCES.md`, y
    `serve_catalog.py` se endureció (solo IPv4 de loopback, cabecera `Host` propia o 403,
    mensaje claro si el puerto está ocupado, aviso de sitio obsoleto con `--rebuild`). Además
    el markdown pasa por DOMPurify y el sitio tiene favicon (sin 404 en cada carga).
14. 👤 **Muestra de encaje de la lámpara** (`projects/lamp-fit-sample/`, modelada el 2026-10-30):
    imprimir los dos anillos (el que recibe, en el PLA translúcido) y medir con calibre lo que dice
    su README: si el reborde entra a mano, si aguanta y la holgura real por lado. El resultado va
    al README de la muestra, al de la lámpara y al probe `fit-calibration`.
15. ✅ 2026-10-30 · Catálogo: el despiece aleja cada bloque en proporción a su distancia al
    centro del conjunto (antes el central y el superior se movían a la vez y no se separaban), y
    la ficha de cada pieza se organiza en pestañas (Modelo 3D · Especificación · Renders ·
    Ilustraciones), con URL propia por pestaña y por dibujo
    (`#/piece/<pieza>/illustrations/<dibujo>`); cambiar de pestaña no recarga el visor. El
    servidor manda `Cache-Control: no-cache` para que una reconstrucción se vea al recargar.

**Catálogo (2026-11-04)** · ✅ Parámetros editables (`POST /api/regenerate`), medidas críticas modelado/especificado, registro de impresión y filtros en la ficha. Verificado con navegador real y `/security-review` sin hallazgos (2026-11-04). Visor: plano de corte por eje con sección rellena, vistas fijas, aristas, rayos X y tamaño del modelo (2026-11-04, verificado con navegador real). Cotas sobre el modelo: al elegir una medida crítica con ubicación se dibuja entre sus dos puntos medidos (`Segment` de `common/measure.py`; las constantes y las medidas de varios sitios no se pueden señalar), con corte y tras regenerar; se oculta con el explode (2026-11-04). Modelo anterior al regenerar: fantasma ámbar por bloque, con casilla, que sigue el explode y el corte (sin tapa) y se quita con «Valores por defecto» o al cambiar de pieza (2026-11-04). Modo claro revisado: el fondo y la rejilla del visor siguen ya al tema del sistema en caliente (2026-11-04). Verificado con Chrome headless por CDP, capturas en `artifacts/verify/viewer-dims/`. Pestaña Referencias con las imágenes que enlaza el README, enlaces a imágenes corregidos (daban 404), parámetros agrupados a partir de 7 y sus valores en la URL, que rellenan los campos sin regenerar (2026-11-05, con OpenCode según `docs/tasks/`; verificado con navegador real).

## Aparcado

Ver la tabla de [roadmap.md → Aparcado](roadmap.md#aparcado): publicar en shared-standard, servidor MCP
de CAD y ensamblajes con movimiento. El catálogo web quedó reabierto a medias el 2026-10-26
(exploración local hecha). El 2026-11-04 se añadieron parámetros editables, medidas críticas, registro de impresión y buscador; queda la publicación (ver decisions.md).
