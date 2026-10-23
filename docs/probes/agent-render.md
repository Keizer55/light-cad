---
# Ficha del probe. La lee /project-audit desde shared-standard; mantenerla al día con el cuerpo.
id: agent-render
title: Cómo ve el agente la pieza
question: >-
  ¿Qué método de render deja a Claude describir correctamente la geometría de una pieza, sin
  dependencias pesadas y en menos de 10 s?
status: por-medir
started: 2026-10-23
decided:
verdict: abierto
evidence:
headline:
harness: scripts/probes/agent-render.py
run: python scripts/probes/agent-render.py
raw: artifacts/probes/agent-render/   # ignorado por git
experiments: [LC-E04]
---

# Cómo ve el agente la pieza

> Sale del principio 1 del [roadmap](../roadmap.md) (verificar antes de generar). De él depende
> `scripts/render.py` y, con él, el bucle de diseño con IA de las fases 3 y 4.

## Pregunta

Para iterar solo, Claude tiene que ver lo que ha modelado. Puede leer PNG, no SVG ni STL. ¿Qué
forma de producir vistas PNG le da la información suficiente para detectar errores de forma?

## Qué decidiría el resultado

Escrito antes de medir (2026-10-23).

- Si un método sin dependencias nuevas (proyección SVG de build123d convertida a PNG) permite
  describir bien las 3 piezas de prueba → se adopta por simple.
- Si solo un método con sombreado (VTK/pyvista sin pantalla, o captura del visor en el navegador)
  lo consigue → se adopta ese y se fija su dependencia.
- Si ninguno baja de 10 s por pieza → se acepta el más fiable y se anota el coste.

## Montaje

| | |
| --- | --- |
| **Datos** | 3 piezas: `example-box`, una con agujeros en varias caras y una con curvas (por definir) |
| **Máquina** | Equipo local, Windows 11 |
| **Versiones** | build123d 0.13.0, Python 3.14 |
| **Alternativas** | Proyección SVG (`ExportSVG`) → PNG · VTK/pyvista offscreen · visor `ocp_viewer` + captura del navegador |

## Métricas

- Acierto: de una lista fija de rasgos por pieza (agujero pasante, chaflán, posición…), cuántos
  identifica Claude solo mirando los PNG.
- Tiempo por pieza y dependencias añadidas.

## Resultados

| Alternativa | Rasgos acertados | Segundos / pieza | Dependencias nuevas |
| --- | --- | --- | --- |
| | | | |

## Decisión (AAAA-MM-DD)

<Pendiente.>

## Cómo repetir

```bash
python scripts/probes/agent-render.py
```

La salida cruda queda en `artifacts/probes/agent-render/<AAAAMMDD_HHMMSS>/`.
