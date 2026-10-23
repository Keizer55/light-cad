---
# Ficha del probe. La lee /project-audit desde shared-standard; mantenerla al día con el cuerpo.
id: ai-cad-workflow
title: Diseñar piezas con IA frente a Fusion 360
question: >-
  ¿Con qué enfoque llega una IA antes a una pieza imprimible que cumple su especificación, y
  cuánto tiempo humano ahorra frente a diseñarla a mano en Fusion 360?
status: por-medir
started: 2026-10-23
decided:
verdict: abierto
evidence:
headline:
harness: projects/<pieza>/README.md   # registro de iteraciones por pieza (fase 3); suite en la fase 4
run: <por definir en la fase 4>
raw: artifacts/probes/ai-cad-workflow/   # transcripciones, renders y STL intermedios; ignorado por git
experiments: [LC-E03, LC-E05]
---

# Diseñar piezas con IA frente a Fusion 360

> El objetivo del proyecto. La fase 3 del [roadmap](../roadmap.md) aporta el registro de
> Claude + build123d sobre piezas reales; la fase 4 compara enfoques sobre una batería fija.

## Pregunta

¿Merece la pena diseñar mis piezas describiéndolas a un LLM en lugar de dibujarlas? ¿Y con qué
lenguaje o herramienta: Claude + build123d, Claude + OpenSCAD, Claude + CadQuery o un servicio de
texto a CAD?

## Qué decidiría el resultado

Escrito antes de medir (2026-10-23).

- Si Claude + build123d consigue la pieza válida (todas las medidas críticas en tolerancia) con
  menos minutos humanos que Fusion en al menos 2 de cada 3 casos → es el flujo por defecto.
- Si otro candidato necesita claramente menos iteraciones (un 30 % menos o más) con la misma
  calidad → se cambia el lenguaje de referencia y se reabre la decisión de build123d en
  `decisions.md`.
- Si un tipo de pieza (curvas orgánicas, roscas) falla con todos los candidatos → ese tipo se
  sigue haciendo a mano y se anota como condición.

## Montaje

| | |
| --- | --- |
| **Datos** | Especificaciones de las piezas de la fase 3 + 2–3 nuevas de dificultad creciente |
| **Máquina** | Equipo local; impresora de `docs/printer.md` |
| **Versiones** | Modelo de Claude y versiones de cada herramienta, fijadas al medir |
| **Alternativas** | Claude + build123d · Claude + OpenSCAD · Claude + CadQuery · servicio de texto a CAD · Fusion 360 a mano (referencia) |

## Métricas

Por pieza y candidato: sólido válido (sí/no) · medidas críticas en tolerancia (n de m) ·
iteraciones hasta imprimible · impresiones hasta válida · minutos de intervención humana.

## Resultados

| Pieza | Candidato | Válido | Medidas OK | Iteraciones | Impresiones | Minutos humanos |
| --- | --- | --- | --- | --- | --- | --- |
| | | | | | | |

## Decisión (AAAA-MM-DD)

<Pendiente.>

## Límites

- Mide piezas pequeñas y funcionales; no dice nada de ensamblajes ni de piezas decorativas.
