---
# Ficha del probe. La lee /project-audit desde shared-standard; mantenerla al día con el cuerpo.
id: fit-calibration
title: Holguras y agujeros reales de mi impresora
question: >-
  ¿Qué holgura por lado da un ajuste a presión, deslizante y libre, y cuánto hay que sobredimensionar
  un agujero vertical, con mi impresora y material habitual?
status: por-medir
started: 2026-10-23
decided:
verdict: abierto
evidence:
headline:
harness: projects/calibration-fit/
run: python projects/calibration-fit/fit.py
raw: artifacts/probes/fit-calibration/   # fotos y medidas; ignorado por git
experiments: [LC-E02]
---

# Holguras y agujeros reales de mi impresora

> Fase 2 del [roadmap](../roadmap.md). Sus resultados sustituyen los valores de partida de
> `common/tolerances.py`; cada valor cambiado cita este probe.

## Pregunta

`common/tolerances.py` tiene valores de manual para una FDM típica con boquilla de 0.4 mm. Sin
los de esta impresora, un encaje que falla no dice si falló el diseño o la máquina.

## Qué decidiría el resultado

Escrito antes de medir (2026-10-23). Los valores concretos de la probeta se fijan al diseñarla.

- Cada holgura (`CLEARANCE_PRESS`, `CLEARANCE_SLIDE`, `CLEARANCE_LOOSE`) pasa a ser el valor más
  pequeño de la probeta que da ese tipo de ajuste en 3 de 3 impresiones.
- `HOLE_OVERSIZE` pasa a ser la media de (nominal − medido) en los agujeros verticales de la galga,
  redondeada a 0.05 mm. Si los horizontales difieren en más de 0.1 mm, se añade un valor aparte.
- Si los resultados varían más de 0.1 mm entre impresiones iguales → primero se calibra la
  impresora (flujo, extrusión) y se repite; no se toca `tolerances.py`.

## Montaje

| | |
| --- | --- |
| **Datos** | Galga de agujeros 2–10 mm y probeta de pines con 0.1–0.5 mm por lado, 3 impresiones |
| **Máquina** | Impresora y perfil de `docs/printer.md` (pendiente) |
| **Versiones** | build123d 0.13.0; laminador y versión, en `docs/printer.md` |
| **Alternativas** | Cada paso de holgura de la probeta |

## Métricas

Diámetros medidos con calibre (media de 2 medidas a 90°) y tipo de ajuste observado por par
(no entra · presión · deslizante · libre).

## Resultados

| Holgura por lado (mm) | Impresión 1 | Impresión 2 | Impresión 3 |
| --- | --- | --- | --- |
| | | | |

## Decisión (AAAA-MM-DD)

<Pendiente.>

## Límites

- Válido para un material y un perfil. Otro material (TPU, ABS) necesita su propia pasada.
