---
# Ficha del probe. La lee /project-audit desde shared-standard; mantenerla al día con el cuerpo.
id: <slug>                      # = nombre del fichero sin .md
title: <Título corto>
question: >-
  <La pregunta, en una frase que se pueda contestar con un número o un sí/no>
status: por-medir               # por-medir | en-curso | medido | descartado
started: AAAA-MM-DD
decided:                        # AAAA-MM-DD cuando hay decisión
verdict: abierto                # adoptar | condicional | descartar | abierto
evidence:                       # A medido · B observado · C criterio
headline: >-
  <La cifra que resume el resultado, p. ej. "0 vs 15 cifras erróneas de 65">
harness: scripts/probes/<slug>.py
run: python scripts/probes/<slug>.py --seed 42
raw: artifacts/probes/<slug>/   # ignorado por git
experiments: []                 # IDs de la ficha de shared-standard, p. ej. [XX-E03]
---

# <Título>

> <Una línea: de qué plan o decisión sale este probe, y qué depende de él.>
> Todo lo de aquí sale de ejecutar el harness; nada viene de la ficha de un modelo.

<!-- Si una medición posterior invalida algo, poner arriba del todo:
> 🛑 **CORRECCIÓN (AAAA-MM-DD)**: <qué estaba mal y dónde está la cifra buena>.
-->

## Pregunta

<Qué se quiere saber y por qué importa ahora.>

## Qué decidiría el resultado

<!-- Escrito ANTES de medir. Si se rellena después, decirlo. -->

- Si <condición medible> → <decisión>.
- Si <otra condición> → <otra decisión>.

## Montaje

| | |
| --- | --- |
| **Datos** | <muestra, tamaño, cómo se eligió, qué se reservó> |
| **Máquina** | <CPU/GPU, RAM> |
| **Versiones** | <librerías, modelos, cuantización> |
| **Alternativas** | <qué se compara> |

## Métricas

<Qué se mide y por qué esa métrica responde a la pregunta.>

## Resultados

| Alternativa | <métrica> | <métrica> | Coste / tiempo |
| --- | --- | --- | --- |
| | | | |

## Lo que dice

1. <Hallazgo, con su número.>

## Hipótesis

<!-- Explicaciones, no mediciones. Cada una con lo que la refutaría. -->

- <Hipótesis>. La refutaría: <medición>.

## Decisión (AAAA-MM-DD)

<Qué se decidió y qué alternativa quedó fuera.>

**Lo que la reabriría:** <condición concreta>.

## Cómo repetir

```bash
<comando exacto, con semilla>
```

La salida cruda queda en `artifacts/probes/<slug>/<AAAAMMDD_HHMMSS>/`.

## Límites

- <Lo que esta medición no contesta.>
