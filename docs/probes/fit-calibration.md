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
harness: projects/calibration-holes/ · projects/calibration-clearance/ · projects/calibration-walls/
run: python projects/calibration-holes/holes.py; python projects/calibration-clearance/clearance.py; python projects/calibration-walls/walls.py
raw: artifacts/probes/fit-calibration/   # fotos y medidas; ignorado por git
experiments: [LC-E02]
---

# Holguras y agujeros reales de mi impresora

> Fase 2 del [roadmap](../roadmap.md). Sus resultados sustituyen los valores de partida de
> `common/tolerances.py`; cada valor cambiado cita este probe.
>
> Este documento es el criterio y la hoja de resultados. **Todavía no hay ninguna medida de las
> probetas de abajo**: las tres están modeladas (2026-11-04) y esperan a imprimirse.

## Pregunta

`common/tolerances.py` tiene valores de manual para una FDM típica con boquilla de 0.4 mm. Sin
los de esta impresora, un encaje que falla no dice si falló el diseño o la máquina.

## Qué decidiría el resultado

Escrito el 2026-11-04, **antes de imprimir las probetas**. Los dos primeros puntos y la regla de
variación vienen de la versión del 2026-10-23; los valores concretos, la escala a mano y las
reglas de la pared mínima se fijan ahora.

El 2026-11-01 ya existía un dato de `calibration-fit` (ver [más abajo](#dato-previo-2026-11-01))
y se conocía al escribir esto: sirvió para elegir el rango 0.10 a 0.50, no para decidir nada.

### Probetas

| Probeta | Qué tiene | Se mide |
| --- | --- | --- |
| [`calibration-holes`](../../projects/calibration-holes/README.md) | 9 agujeros verticales y 9 horizontales, Ø2 a Ø10 en pasos de 1, modelados a su nominal (sin `HOLE_OVERSIZE`), rotulados `2` a `10` | Diámetro impreso de cada uno |
| [`calibration-clearance`](../../projects/calibration-clearance/README.md) | 9 pines sueltos de fuste Ø6.00 y una placa de 6 mm con 9 alojamientos pasantes de Ø6.20, 6.30 … 7.00 (holgura por lado 0.10, 0.15 … 0.50), rotulados `0.10` a `0.50` | Ajuste a mano de cada par; fuste y alojamiento con calibre |
| [`calibration-walls`](../../projects/calibration-walls/README.md) | 9 paredes de 6 mm de alto y 9 nervios de 0.6 mm de relieve, de 0.4 a 2.0 en pasos de 0.2, rotulados `0.4` a `2.0` | Grosor impreso y si salen enteros |

`calibration-fit` (agujeros de 1.0 a 2.0 mm para el eje de la rueda) es otra pieza, ya impresa, y
no forma parte de esta probeta.

### Cómo se juzga a mano cada ajuste

Se prueba cada pin en **su** alojamiento (el rótulo de la cabeza coincide con el de la placa), con
la placa apoyada en la mesa. Cuatro resultados posibles, en este orden:

| Resultado | Qué se nota |
| --- | --- |
| **no entra** | Con el pulgar, empujando y girando, el fuste no baja hasta que la cabeza toca la placa |
| **presión** | Entra del todo solo empujando con fuerza (pulgar o la palma de la mano). Al soltar no se mueve, y sacarlo exige tirar de la cabeza con esfuerzo claro |
| **deslizante** | Entra y sale empujando con la yema de los dedos, con roce continuo que se nota a lo largo del recorrido. No cae por su peso al dejarlo en la boca del alojamiento |
| **libre** | Sin roce apreciable: puesto en la boca del alojamiento y soltado, cae solo hasta que la cabeza toca la placa, y se nota juego lateral al moverlo |

Para no depender del ánimo del día: se prueban los nueve pares seguidos y por orden de holgura, y
la secuencia tiene que ser monótona (no entra → presión → deslizante → libre, sin volver atrás).
Un par que rompe el orden se anota y se repite a mano antes de dar el resultado por bueno. Si
sigue rompiéndolo, la medida de esa impresión no cuenta y se imprime otra.

### Cómo se mide con calibre

- **Sentido de inserción**: cada pin se mete **de punta, por la cara superior** de la placa (la
  contraria a la cama) y sale por la boca del lado de la cama. La punta del pin y esa boca llevan un
  chaflán de 0.4 mm (`LEAD_CHAMFER`) para que el pie de elefante de las primeras capas no decida el
  ajuste. Fuste y alojamiento se miden **a media altura, lejos de los chaflanes**.
- **Fuste del pin**: mordazas exteriores, a media altura del fuste (4 mm sobre la punta), dos
  lecturas a 90° y se anota la media, a 0.01 mm.
- **Alojamiento**: mordazas interiores (o un pasador de calibre si se tiene), a media altura del
  agujero, dos lecturas a 90°, media a 0.01 mm.
- **Holgura real por lado** = (alojamiento − fuste) / 2.
- **Agujeros de `calibration-holes`**: mordazas interiores, dos lecturas a 90°, media, para los
  grandes. Las mordazas interiores del calibre **no miden de forma fiable los agujeros más
  pequeños (aproximadamente Ø2 y Ø3)**: esos se miden con el vástago de brocas o con pasadores
  calibrados, tomando **el mayor que pasa** (el diámetro impreso queda entre ese y el siguiente
  que no pasa). **Se anota el método usado en cada agujero** (calibre, broca o pasador, y el
  valor) en la hoja de resultados; la media de la regla 3 mezcla métodos y por eso se apunta cuál
  fue cuál. En un
  horizontal las dos lecturas son una **a lo ancho** (X) y otra **arriba-abajo** (Z): se anotan por
  separado, porque la de arriba-abajo es la que se hunde al imprimir en voladizo.
- **Paredes y nervios**: mordazas exteriores a mitad del largo, dos lecturas separadas 3 mm,
  media. Se anota también si la pared o el nervio salió entero, hueco, partido o a medias.
- **Compensación de pie de elefante** de Bambu Studio: se anota su valor antes de imprimir y se
  mantiene igual en las 3 impresiones (también en `docs/printer.md`). Cambiarla entre impresiones
  cambiaría justo lo que miden los chaflanes de la probeta de holguras.
- Todo se hace con la pieza a temperatura ambiente, al menos una hora después de imprimirla.

### Reglas de decisión

Se aplican al terminar las **3 impresiones** de cada probeta, no antes.

1. **Variación.** Para cada medida de calibre (diámetro de fuste, de alojamiento, de agujero, grosor
   de pared), si el máximo y el mínimo de las 3 impresiones difieren en **más de 0.1 mm** → no se
   decide nada: primero se calibra la impresora (flujo, extrusión, temperatura) y se repiten las
   impresiones. No se toca `tolerances.py`.
2. **Holguras.** Cada una pasa a ser la holgura por lado **más pequeña** de la probeta que da ese
   ajuste en **3 de 3** impresiones:
   - `CLEARANCE_PRESS`: la más pequeña con resultado *presión* en las 3.
   - `CLEARANCE_SLIDE`: la más pequeña con resultado *deslizante* en las 3.
   - `CLEARANCE_LOOSE`: la más pequeña con resultado *libre* en las 3.
   Si el ajuste cambia de una impresión a otra en la misma holgura, esa holgura no vale y se mira
   la siguiente. Si ningún par da un ajuste (el primero ya es *deslizante*, o el último aún no es
   *libre*), el rango de la probeta se queda corto: se amplía y se repite, no se extrapola.
   Los valores son los **modelados** (0.10, 0.15 …), que son los que se pondrán en `tolerances.py`;
   la holgura real medida con calibre no sustituye ese valor, sirve para comprobar el orden (debe
   crecer con el rótulo; un par que se desvía más de 0.05 del vecino se repite) y para explicar un
   resultado.
3. **Agujeros.** `HOLE_OVERSIZE` pasa a ser la media de (nominal − medido) en los **agujeros
   verticales** de `calibration-holes` (los 9, en las 3 impresiones), redondeada a 0.05 mm. Si la
   media de los **horizontales** (con la lectura a lo ancho) difiere de la de los verticales en más
   de 0.1 mm, se añade un valor aparte para ellos. Si la lectura arriba-abajo de los horizontales
   difiere de la de a lo ancho en más de 0.1 mm, se anota como regla de diseño (los agujeros
   horizontales grandes salen ovalados) y no se corrige con un número.
   Los agujeros de `calibration-fit` (Ø1 a Ø2) **no entran** en esa media: son otra probeta y otro
   rango de tamaños.
4. **Pared y detalle mínimos.**
   - `MIN_FEATURE` pasa a ser la **anchura del nervio más fino que sale entero** a lo largo de sus
     10 mm y con un grosor medido a ±0.1 mm del nominal **en las 3 impresiones, más un paso de 0.2
     mm de margen**.
   - `MIN_WALL` es un margen de diseño (3 perímetros), no el límite de la impresora: **solo cambia
     al alza**, si la pared de 1.2 mm no sale entera y a ±0.1 mm del nominal en las 3. Si la de 1.2
     sale bien, se queda en 1.2.
5. **Redondeo y cita.** Todo valor nuevo se redondea a 0.05 mm, y en su comentario de
   `tolerances.py` se cita este probe, la fecha y el material. Si algo no se pudo decidir, el valor
   queda como estaba.
6. **Un material por pasada.** La calibración vale para un material y un perfil. La **primera
   pasada es con PLA** y se escribe como tal en `tolerances.py`. **PETG necesita su pasada propia**
   (otras 3 impresiones de cada probeta, otra hoja de resultados abajo): sus números no se deducen
   de los del PLA, y no se mezclan en los mismos valores de `tolerances.py` mientras el archivo
   tenga una sola columna por constante.
7. **Cómo se aplica la holgura al diseñar.** Los alojamientos de `calibration-clearance` se
   modelan a `pin + 2 × holgura` **sin** `HOLE_OVERSIZE`, así que las holguras medidas ya incluyen
   lo que la impresora cierra un agujero redondo vertical. **Pendiente de decidir con los
   números**: si al diseñar un alojamiento se usa solo `CLEARANCE_*` (y `HOLE_OVERSIZE` queda para
   agujeros de tornillos y ejes), o las dos cosas. Lo que se decida va a `docs/decisions.md` y al
   comentario de `tolerances.py`; hasta entonces no se suman.

### Prueba de cierre de la fase 2

El criterio de cierre del roadmap pide **un pin y un alojamiento diseñados con
`CLEARANCE_SLIDE`, y un agujero de M3 con `SCREW_CLEARANCE_HOLE["M3"]`**, que encajen a la primera
con el material habitual. Esa pieza de verificación **no está hecha y viene después de actualizar
`tolerances.py`**: se diseña con los valores nuevos, con su especificación antes del código, y se
imprime una sola vez. Hacerla ahora probaría los valores de manual, que es justo lo que esta probeta
sustituye. La fase 2 no se cierra hasta que esa pieza se imprima y encaje.

## Montaje

| | |
| --- | --- |
| **Datos** | `calibration-holes` (Ø2 a Ø10, verticales y horizontales), `calibration-clearance` (9 pares, 0.10 a 0.50 mm por lado en pasos de 0.05) y `calibration-walls` (0.4 a 2.0 mm), 3 impresiones de cada una |
| **Máquina** | Bambu Lab A1, boquilla de 0.4 mm. El perfil, la versión del laminador, la placa y el filamento, **sin confirmar** en [`docs/printer.md`](../printer.md): se anotan antes de la primera impresión y no cambian entre las 3 |
| **Versiones** | build123d 0.13.0; laminador y versión, en `docs/printer.md` |
| **Alternativas** | Cada paso de holgura del pin y el alojamiento; cada diámetro de agujero; cada grosor de pared |

### Qué imprimir

Las tres probetas caben juntas en una placa de 256 × 256 mm (142 × 36, 91 × 24 y 87 × 36 mm). Una
impresión = las tres probetas en el **mismo trabajo**, para que compartan temperatura, flujo y
refrigeración. Se repite 3 veces, en tres trabajos distintos (preferiblemente en días o arranques
distintos, para que la repetición también pese). El orden de los modelos en la placa no importa,
pero se deja constante. Pines y placa de alojamientos van en el mismo trabajo, siempre.

## Métricas

Diámetros medidos con calibre (media de 2 medidas a 90°) y tipo de ajuste observado por par
(no entra · presión · deslizante · libre), según las tablas de arriba. Cualquier decisión se toma
sobre estas métricas, no sobre una impresión que se vea bien.

## Resultados

Una hoja por material. **Vacías: no hay ninguna medida todavía.** Se anota la fecha de cada
impresión y el commit de las piezas en el registro de impresión del README de cada probeta.

### PLA (primera pasada)

Material y perfil: ❓ (anotar marca y color, perfil de Bambu Studio y versión).

#### Ajuste de cada par (a mano)

Cada celda: no entra · presión · deslizante · libre.

| Holgura por lado (mm) | Impresión 1 | Impresión 2 | Impresión 3 | ¿Igual en las 3? |
| --- | --- | --- | --- | --- |
| 0.10 | | | | |
| 0.15 | | | | |
| 0.20 | | | | |
| 0.25 | | | | |
| 0.30 | | | | |
| 0.35 | | | | |
| 0.40 | | | | |
| 0.45 | | | | |
| 0.50 | | | | |

#### Medidas con calibre de los pares (mm)

| Holgura modelada | Fuste 1 | Alojam. 1 | Fuste 2 | Alojam. 2 | Fuste 3 | Alojam. 3 | Holgura real por lado (media) |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 0.10 | | | | | | | |
| 0.15 | | | | | | | |
| 0.20 | | | | | | | |
| 0.25 | | | | | | | |
| 0.30 | | | | | | | |
| 0.35 | | | | | | | |
| 0.40 | | | | | | | |
| 0.45 | | | | | | | |
| 0.50 | | | | | | | |

Variación máxima − mínima entre las 3 impresiones (regla 1): fuste ____ · alojamiento ____ mm.

Compensación de pie de elefante de Bambu Studio usada en las 3 impresiones: ____ (sin confirmar;
no se da por supuesto ningún valor por defecto).

#### Agujeros (mm)

| Nominal | Método (calibre · broca · pasador) | Vertical 1 | Vertical 2 | Vertical 3 | Cierre vertical (nominal − media) | Horizontal, ancho (media de 3) | Horizontal, arriba-abajo (media de 3) | Cierre horizontal (nominal − ancho) |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 2 | | | | | | | | |
| 3 | | | | | | | | |
| 4 | | | | | | | | |
| 5 | | | | | | | | |
| 6 | | | | | | | | |
| 7 | | | | | | | | |
| 8 | | | | | | | | |
| 9 | | | | | | | | |
| 10 | | | | | | | | |
| **Media** | | | | | | | | |

#### Paredes y nervios (mm)

| Nominal | Pared medida (media de 3) | ¿Entera en las 3? | Nervio medido (media de 3) | ¿Entero en las 3? |
| --- | --- | --- | --- | --- |
| 0.4 | | | | |
| 0.6 | | | | |
| 0.8 | | | | |
| 1.0 | | | | |
| 1.2 | | | | |
| 1.4 | | | | |
| 1.6 | | | | |
| 1.8 | | | | |
| 2.0 | | | | |

### PETG (segunda pasada, aparte)

No empezada. Se repite todo lo anterior con PETG en una hoja idéntica, con sus propias 3
impresiones. Hasta entonces, ningún valor de `tolerances.py` vale para PETG.

### Dato previo (2026-11-01)

Un dato de `calibration-fit`, impreso y medido antes de escribir el criterio de arriba, con
material y perfil sin anotar. **No es una decisión ni entra en las medias de arriba.**

| Pieza | Lo medido |
| --- | --- |
| `calibration-fit`, 11 agujeros de Ø1.0 a Ø2.0 | Un eje de 1.4 mm encajó mejor en el agujero modelado a 1.7 mm. Equivale a que la impresora cierra ese agujero unos 0.3 mm. La rueda del Lotus 11 usa 1.7 mm por eso |

## Decisión (AAAA-MM-DD)

<Pendiente: se rellena aplicando las reglas de arriba cuando haya las 3 impresiones de cada
probeta con PLA. Valor a valor: `CLEARANCE_PRESS`, `CLEARANCE_SLIDE`, `CLEARANCE_LOOSE`,
`HOLE_OVERSIZE` (y el horizontal si procede), `MIN_FEATURE`, `MIN_WALL`.>

## Límites

- Válido para un material y un perfil. **PLA primero; PETG necesita su propia pasada**; otro
  material (TPU, ABS) también.
- Solo agujeros y pines redondos de Ø2 a Ø10 con eje vertical (y agujeros horizontales sin pin).
  Un encaje con el pin tumbado, con formas no redondas o con otro tamaño de pin no está probado.
- Una holgura de ajuste a mano es una apreciación; la escala de arriba la acota, pero no la
  convierte en una medida de fuerza.
- Un solo material en el comentario de cada constante de `tolerances.py` mientras el archivo no
  tenga columnas por material.
- La prueba de cierre de la fase 2 (pin con `CLEARANCE_SLIDE` y agujero de M3) es posterior a esta
  decisión y no forma parte de ella.
