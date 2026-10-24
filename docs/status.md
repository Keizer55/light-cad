# Estado

> **2026-10-24** · Fase 1 en curso: tests y ruff en verde, pre-commit activo, historial sin secretos
> y auditoría de seguridad hecha (2 bajas, corregidas). Render para el agente listo
> (`scripts/render.py`, decidido con el probe `agent-render`); siguen el visor y el helper de medidas.
> El plan completo, en [roadmap.md](roadmap.md).

La única fuente de estado del proyecto. El README enlaza aquí y no lo repite. Se actualiza en el
mismo commit que cierra o abre un hito.

## Hitos

| | Hito | Cerrado | Cómo se verificó |
| --- | --- | --- | --- |
| ✅ | Fase 0 — Base del repo: build123d, `common/`, `example-box` | 2026-10-23 | `python projects\example-box\box.py` genera STEP y STL (commit `2ef32a3`) |
| 🚧 | Fase 1 — Estándar y verificación automática | | Estructura del estándar (2026-10-23); `pytest` 8 passed, `ruff check .` limpio y pre-commit instalado (2026-10-24). Historial sin secretos y `/security-audit` sin hallazgos abiertos (2026-10-24). Render para el agente (2026-10-24). Faltan visor y helper de medidas |
| 🔲 | Fase 2 — Calibrar mi impresora | | |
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
6. Visor: instalar `ocp_viewer`, fijarlo en `requirements.txt` y añadir `.claude/launch.json`.
7. Helper para afirmar medidas críticas en los tests; usarlo en el test de `example-box`.
8. Cerrar la fase 1: actualizar este fichero y `roadmap.md`.

**Preparar fase 2 y 3**

9. 👤 Datos de la impresora para `docs/printer.md`: modelo, boquilla, materiales, laminador.
10. Diseñar `projects/calibration-holes/` y `projects/calibration-fit/` y escribir el criterio del
    probe [`fit-calibration`](probes/fit-calibration.md) con los valores concretos.
11. 👤 Lista de 1–3 piezas reales para la fase 3, con lo que tienen que encajar.

## Aparcado

Ver la tabla de [roadmap.md → Aparcado](roadmap.md#aparcado): publicar en shared-standard, catálogo web,
servidor MCP de CAD y ensamblajes con movimiento.
