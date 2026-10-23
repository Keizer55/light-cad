# Estado

> **2026-10-23** · Fase 0 cerrada y estructura del estándar montada. En curso: fase 1
> (verificación automática). El plan completo, en [roadmap.md](roadmap.md).

La única fuente de estado del proyecto. El README enlaza aquí y no lo repite. Se actualiza en el
mismo commit que cierra o abre un hito.

## Hitos

| | Hito | Cerrado | Cómo se verificó |
| --- | --- | --- | --- |
| ✅ | Fase 0 — Base del repo: build123d, `common/`, `example-box` | 2026-10-23 | `python projects\example-box\box.py` genera STEP y STL (commit `2ef32a3`) |
| 🚧 | Fase 1 — Estándar y verificación automática | | Estructura del estándar hecha el 2026-10-23; faltan tests en verde, lint, render y auditoría |
| 🔲 | Fase 2 — Calibrar mi impresora | | |
| 🔲 | Fase 3 — Primera pieza útil diseñada con IA | | |
| 🔲 | Fase 4 — Comparar enfoques de IA para CAD | | |
| 🔲 | Fase 5 — Librería común y catálogo | | |

`✅` hecho · `🚧` en curso · `🔲` pendiente

## Abierto

Lo siguiente que toca, por orden. Cada línea se puede empezar mañana. `👤` = necesita al usuario.

**Fase 1**

1. Instalar las dependencias de desarrollo en el venv: `pip install -r requirements-dev.txt`.
2. Correr `python -m pytest` y `ruff check .`; arreglar lo que salga hasta tenerlos en verde.
3. `pre-commit install` y escanear el historial: instalar gitleaks (`scoop install gitleaks`) y
   `gitleaks git -v`.
4. Primera auditoría de seguridad: `/security-audit light-cad` desde shared-standard.
5. Probe [`agent-render`](probes/agent-render.md): probar los métodos de render y elegir uno.
6. Escribir `scripts/render.py` con el método elegido (cuatro vistas PNG en `artifacts/renders/`).
7. Visor: instalar `ocp_viewer`, fijarlo en `requirements.txt` y añadir `.claude/launch.json`.
8. Helper para afirmar medidas críticas en los tests; usarlo en el test de `example-box`.
9. Cerrar la fase 1: actualizar este fichero y `roadmap.md`.

**Preparar fase 2 y 3**

10. 👤 Datos de la impresora para `docs/printer.md`: modelo, boquilla, materiales, laminador.
11. Diseñar `projects/calibration-holes/` y `projects/calibration-fit/` y escribir el criterio del
    probe [`fit-calibration`](probes/fit-calibration.md) con los valores concretos.
12. 👤 Lista de 1–3 piezas reales para la fase 3, con lo que tienen que encajar.

## Aparcado

Ver la tabla de [roadmap.md → Aparcado](roadmap.md#aparcado): publicar en shared-standard, catálogo web,
servidor MCP de CAD y ensamblajes con movimiento.
