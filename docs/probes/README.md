# Probes

Cada probe existe porque una decisión se discutió y se resolvió con números en lugar de con
una opinión. Plantilla: [`_template.md`](_template.md).

| Probe | Pregunta | Veredicto | Léelo cuando |
| --- | --- | --- | --- |
| [`agent-render`](agent-render.md) | ¿Qué render deja a Claude ver bien la pieza? | ✅ adoptar: aristas proyectadas + Pillow (15/15 rasgos, 0 dependencias nuevas) | Vas a escribir o cambiar `scripts/render.py` |
| [`fit-calibration`](fit-calibration.md) | ¿Qué holguras y sobredimensión de agujeros da mi impresora? | ⏳ abierto | Vas a tocar `common/tolerances.py` o un encaje falla |
| [`ai-cad-workflow`](ai-cad-workflow.md) | ¿Con qué enfoque diseña mejor una IA mis piezas, frente a Fusion 360? | ⏳ abierto | Vas a diseñar una pieza con IA o a cambiar de lenguaje CAD |

**Veredicto**: ✅ adoptar · 🟡 condicional · ❌ descartar · ⏳ abierto.

## Reglas

- **El criterio de decisión se escribe antes de medir.** Si se escribe después, se dice.
- **El harness se commitea** (`scripts/probes/<slug>.py`) y su docstring enlaza este documento.
  La salida cruda va a `artifacts/probes/<slug>/` y no entra en git: se reproduce con la semilla.
- **Una corrección no borra**: se pone un banner `🛑 CORRECCIÓN (fecha)` arriba y se enlaza la
  medición buena.
- **Hipótesis aparte**: lo que explica un resultado sin haberlo medido va en su sección, con lo
  que lo refutaría.
- **El frontmatter manda**: si cambia el veredicto, se cambia arriba y en esta tabla.
