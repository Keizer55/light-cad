# Roadmap — `light-cad`

> Fases, en orden. Cada una termina en algo que se puede usar o medir, no en un conjunto de
> ficheros terminados.
>
> El criterio de cierre de cada fase se comprueba ejecutando algo o con un calibre sobre una
> pieza impresa. Si no se puede comprobar así, no es un criterio.
>
> Este documento es el plan. **Qué está hecho hoy** vive en [status.md](status.md); al cerrar una
> fase se actualizan los dos en el mismo commit.

## Principios de secuenciación

Por qué este orden y no otro. Estos cinco deciden todo lo demás:

1. **Verificar antes de generar.** Antes de pedirle a un LLM que diseñe, el repo tiene que poder
   decir solo si una pieza es válida (construye un sólido, mide lo que debe) y dejar que el agente
   la *vea*. Si cada iteración necesita que yo abra un visor para mirar, el flujo con IA no es más
   rápido que Fusion y la comparación de la fase 4 no mide nada.
2. **Calibrar antes de diseñar encajes.** Una pieza que no encaja puede fallar por el diseño o por
   la impresora. Sin las holguras reales de *mi* impresora en `common/tolerances.py`, no se puede
   saber cuál de las dos falló, y el probe de la IA mediría ruido.
3. **La especificación es el prompt y el criterio de aceptación.** Cada pieza empieza por un
   README con sus medidas críticas y encajes. Es lo que se le da al LLM y lo que se mide con el
   calibre. Sin ella, "lo hizo bien" es una opinión.
4. **Piezas reales antes que comparativas.** La comparación de enfoques (fase 4) usa las
   especificaciones de piezas que ya se imprimieron y se usan (fase 3), no demos inventadas para
   la ocasión.
5. **`common/` crece por extracción.** Una utilidad entra en `common/` cuando dos piezas la
   repiten, no antes. La librería sale de las piezas, no al revés.

---

## Fase 0 — Base del repo · **hecha** (2026-10-23)

Entorno build123d 0.13 con Python 3.14, `common/export.py` (STEP + STL), `common/tolerances.py`
(valores de partida FDM, sin calibrar) y la pieza de ejemplo `projects/example-box/`.

**Cerrada cuando:** `python projects\example-box\box.py` genera `example-box.step` y
`example-box.stl`. Verificado el 2026-10-23 (commit `2ef32a3`).

---

## Fase 1 — Estándar y verificación automática · **hecha** (2026-10-23 → 2026-10-30)

El repo se comprueba solo, y el agente puede ver lo que diseña.

### Qué puedo hacer al terminarla

Pedirle a Claude una pieza y que sea él quien detecte que no construye, que mide mal o que tiene
una forma rara, sin que yo abra nada hasta que merezca la pena imprimirla.

### Qué incluye

| Pieza | Nota |
| --- | --- |
| Estructura del estándar | README, CLAUDE.md, `docs/` (status, roadmap, decisiones, probes), seguridad, tests. **Hecho el 2026-10-23** |
| Tests de piezas | `tests/test_projects.py`: cada script de `projects/` construye un sólido válido con volumen positivo. **Hecho el 2026-10-24**: 8 passed |
| Lint | ruff configurado en `pyproject.toml`; `ruff check .` limpio. **Hecho el 2026-10-24** |
| Escaneo de secretos | `pre-commit install` y `gitleaks git` del historial: 0 hallazgos. **Hecho el 2026-10-24** |
| Primera auditoría de seguridad | `/security-audit light-cad` desde shared-standard. **Hecho el 2026-10-24**: 2 bajas, corregidas |
| Visor | `ocp_viewer` fijado en `requirements.txt`, `.claude/launch.json` para abrirlo en el panel de vista previa y `scripts/view.py <pieza>` para enviar una pieza al navegador. **Hecho el 2026-10-25**: verificado con un navegador real (Chrome headless): la pieza se ve con su agujero y su chaflán y gira con el arrastre; el comando de `launch.json` levanta el visor en `127.0.0.1:3939` |
| Catálogo web local | `scripts/build_catalog.py` genera el sitio estático en `artifacts/web/` (GLB por bloque, renders, anatomías, docs) y `scripts/serve_catalog.py` lo sirve por localhost: SPA con rejilla de piezas, visor 3D con explode y toggles, descargas STL/STEP y documentos. **Hecho el 2026-10-26**: verificado con navegador real (13 comprobaciones, capturas en `artifacts/verify/catalog/`) **Ampliado el 2026-11-04**: parámetros editables que regeneran el modelo (`POST /api/regenerate`, subproceso, validado), medidas críticas modelado/especificado, registro de impresión por pieza y buscador con filtros; verificado con navegador real. |
| Render para el agente | `scripts/render.py <pieza>`: vistas isométrica, frontal, superior y lateral en PNG en `artifacts/renders/<pieza>/`, que Claude puede leer. El método se decide con el probe [`agent-render`](probes/agent-render.md). **Hecho el 2026-10-24**: aristas proyectadas + Pillow; los PNG de `example-box` son idénticos a los que describió correctamente el agente ciego del probe |
| Comprobación de medidas | Un helper en `tests/` (o `common/`) para afirmar medidas críticas (`bounding_box`, diámetros, posiciones) desde el test de cada pieza. **Hecho el 2026-10-30**: `common/measure.py` (`size`, `thickness`, `gap`, `holes`, `hole_at`), usado por los tests de `example-box` y de la lámpara |
| Plantilla de pieza | `projects/_template/`. **Hecho el 2026-10-23** |

### Qué NO incluye, a propósito

Ninguna pieza nueva, ninguna calibración, ningún servicio externo.

**Cerrada cuando:** `pytest` pasa construyendo todas las piezas; `ruff check .` sale limpio; el
pre-commit está instalado; `python scripts/render.py example-box` deja cuatro PNG que Claude lee
y describe correctamente (agujero centrado, chaflán en las aristas); y hay una auditoría de
seguridad sin hallazgos altos. Verificado el 2026-10-30 (detalle en [status.md](status.md)).

---

## Fase 2 — Calibrar mi impresora · en curso (desde 2026-11-04)

Las tolerancias de `common/tolerances.py` dejan de ser valores de manual.

Lo que se puede hacer sin impresora está hecho (2026-11-04): las tres probetas modeladas y con test, y el criterio del probe escrito con sus valores. **Falta imprimir y medir**; la fase no se puede cerrar sin piezas impresas.

### Qué incluye

| Pieza | Nota |
| --- | --- |
| Ficha de la impresora | `docs/printer.md`: modelo, boquilla, materiales, laminador y perfil. **Empezada el 2026-10-30** (Bambu Lab A1 y valores de fábrica); el 2026-11-04 el usuario añadió Bambu Studio y los materiales PLA o PETG (PETG con fila propia). Faltan marca y color del filamento, placa, versión del laminador, perfil y boquilla instalada, **del usuario** |
| Galga de agujeros | `projects/calibration-holes/`: agujeros verticales y horizontales de 2 a 10 mm, cada uno rotulado con su nominal. **Modelada el 2026-11-04**; falta imprimirla y medirla |
| Probeta de holguras | `projects/calibration-clearance/`: 9 pines y alojamientos con holgura de 0.10 a 0.50 mm por lado, en pasos de 0.05. **Modelada el 2026-11-04**; falta imprimirla y medirla. (`projects/calibration-fit/` es otra pieza: agujeros de eje de 1.0 a 2.0 mm, impresa y medida el 2026-11-01; ver [decisions.md](decisions.md)) |
| Pared y detalle mínimos | `projects/calibration-walls/`: una tira con paredes y relieves de 0.4 a 2 mm. **Modelada el 2026-11-04**; falta imprimirla y medirla |
| Probe | [`fit-calibration`](probes/fit-calibration.md): se imprime, se mide con calibre y se decide cada valor. **Criterio con los valores concretos escrito el 2026-11-04**, antes de imprimir; hoja de resultados vacía. Primera pasada con PLA; PETG necesita la suya |
| Actualizar tolerancias | Cada valor cambiado en `common/tolerances.py` cita el probe y la fecha. Ninguno cambiado todavía |
| Pieza de verificación | El pin y el alojamiento con `CLEARANCE_SLIDE` y el agujero de M3 del criterio de cierre. **Se diseña después de actualizar las tolerancias**, no antes: probaría los valores de manual |

**Cerrada cuando:** un pin y un alojamiento diseñados con `CLEARANCE_SLIDE`, y un agujero de M3
con `SCREW_CLEARANCE_HOLE["M3"]`, salen de la impresora y encajan como deben **a la primera**, con
el material habitual (la primera pasada, PLA).

---

## Fase 3 — Primera pieza útil diseñada con IA · pendiente

La primera pieza que uso de verdad, y que no he dibujado yo.

### Qué incluye

| Pieza | Nota |
| --- | --- |
| Elegir piezas | 1 a 3 piezas reales y pequeñas (soporte, adaptador, caja con tapa…). **Las elige el usuario** |
| Especificación | README de cada pieza con medidas críticas, encajes y restricciones de impresión, escrito antes del código |
| Diseño con Claude | Claude escribe el script desde la especificación; se itera con tests y renders |
| Imprimir y medir | Las medidas críticas, con calibre; el resultado en el README de la pieza |
| Registro | Por pieza: iteraciones hasta imprimible, impresiones hasta válida, minutos de intervención humana, qué falló. Alimenta el probe [`ai-cad-workflow`](probes/ai-cad-workflow.md) |

**Cerrada cuando:** al menos una pieza está impresa, cumple todas sus medidas críticas y está en
uso, diseñada sin abrir Fusion 360, con su registro de iteraciones completo.

---

## Fase 4 — Comparar enfoques de IA para CAD · pendiente

¿Es Claude + build123d la mejor forma de que una IA diseñe mis piezas, o solo la primera que probé?

### Qué incluye

| Pieza | Nota |
| --- | --- |
| Batería de casos fija | Las especificaciones de la fase 3 más 2–3 nuevas de dificultad creciente (encajes, roscas, piezas con curvas) |
| Candidatos | Claude + build123d (referencia) · Claude + OpenSCAD · Claude + CadQuery · Claude + SolidCraft vía MCP (CAD paramétrico al estilo Fusion; candidato, no reabre el MCP aparcado) · un servicio de texto a CAD paramétrico · Fusion 360 a mano como referencia humana. Texto a malla (modelos generativos) solo para piezas decorativas, fuera de la comparación de encajes |
| Métricas | Sólido válido · medidas críticas dentro de tolerancia · iteraciones hasta imprimible · minutos humanos · encaja a la primera impresión |
| Suite | Si la comparación se repite, añadir el módulo `probe-suite` del estándar (`benchmarks/suite.yaml`, `candidates.yaml`, resultados en CSV) |
| Probe | [`ai-cad-workflow`](probes/ai-cad-workflow.md) con veredicto; experimento en la ficha de shared-standard |

**Cerrada cuando:** el probe tiene veredicto con evidencia A (medido sobre la batería fija) y la
decisión está en `docs/decisions.md`: qué enfoque es el de por defecto y para qué tipo de pieza.

---

## Fase 5 — Librería común y catálogo · pendiente

### Qué incluye

| Pieza | Nota |
| --- | --- |
| Extraer a `common/` | Lo que se haya repetido en dos o más piezas: cajas con tapa, alojamientos para insertos roscados, clips, bisagras |
| README de cada pieza con render | Para encontrar una pieza sin abrir el script |
| Decidir si se publica | Si entra en el portfolio de shared-standard y cómo. **Decisión del usuario** |

**Cerrada cuando:** dos piezas nuevas se diseñan usando solo bloques de `common/` y parámetros,
sin geometría repetida.

---

## Aparcado

Decidido no hacerlo ahora, con el motivo, para no reabrirlo sin querer.

| Idea | Por qué no ahora | Qué la reabriría |
| --- | --- | --- |
| Publicar en el portfolio de shared-standard | Decisión del usuario (2026-10-23): no hasta que haya piezas que enseñar | Fase 3 cerrada y el usuario lo pide |
| Catálogo web con visor y parámetros | Sin piezas, no hay catálogo. **Reabierto el 2026-10-26 a medias**: la exploración (visor 3D en localhost) está hecha, y el 2026-11-04 se añadieron parámetros editables (`POST /api/regenerate`), medidas críticas, registro de impresión y filtros; falta solo publicar | Fase 5, más de 10 piezas, o publicar fuera de esta máquina |
| Servidor MCP de CAD para el agente | El agente ya escribe y ejecuta Python; un MCP solo añade una capa | El render o la medición desde scripts se queda corto en la fase 1 |
| Ensamblajes con movimiento | Fuera del alcance de "piezas pequeñas" | Una pieza real de la fase 3 lo necesita |
