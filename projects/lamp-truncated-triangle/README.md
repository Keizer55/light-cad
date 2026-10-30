# Lámpara de triángulo truncado

> Lámpara de sobremesa en tres bloques apilados, con un casquillo E27 de cable dentro. El
> cuerpo central es de PLA translúcido para que se vea la luz.

| | |
| --- | --- |
| **Estado** | 🚧 modelo v2 hecho el 2026-10-26 (placa más baja, planta más ancha y medidas de la bombilla de tu boceto; construye y pasa los tests); pendiente de tu revisión y de imprimir. El v1 del 2026-10-25 queda en el historial de git |
| **Diseño** | IA (Claude + build123d) |
| **Script** | [`part.py`](part.py) |

## Boceto

[`boceto.jpg`](boceto.jpg): dibujo a mano con la lámpara en tres bloques (5 + 10 + 5 cm), el cable
saliendo por el bloque inferior y la planta, un triángulo equilátero truncado.

Fotos del casquillo real, que es lo que hay que sujetar:

- [`foto-casquillo-rosca.jpg`](foto-casquillo-rosca.jpg): el casquillo con su rosca fina en el
  extremo del cable y la tuerca moleteada que se enrosca en ella.
- [`foto-casquillo-regla.jpg`](foto-casquillo-regla.jpg): el casquillo junto a una regla.
- [`foto-bombilla-casquillo-regla.jpg`](foto-bombilla-casquillo-regla.jpg) (2026-10-26): la bombilla
  ya enroscada en el casquillo, junto a una regla.
- [`boceto-bombilla-casquillo-cotas.jpg`](boceto-bombilla-casquillo-cotas.jpg) (2026-10-26): tus cotas
  de esa misma pieza: bombilla 9 cm, casquillo 6 cm, tuerca 2 cm, casquillo de 4 cm de diámetro y
  el globo de la bombilla con una cota vertical que se lee "6 cm".
- [`foto-casquillo-anuncio-modelos.avif`](foto-casquillo-anuncio-modelos.avif), [`foto-casquillo-anuncio-cotas.avif`](foto-casquillo-anuncio-cotas.avif) y
  [`foto-casquillo-anuncio-ficha.png`](foto-casquillo-anuncio-ficha.png): fotos y ficha del anuncio (E27 sin bombilla, cable de 180 cm).

Leyenda del estado de cada dato: ✅ lo has dado tú, está en el boceto o se ve en tus fotos ·
⚠️ sale del anuncio, de una foto o de una estimación, y no está medido con calibre · ❓ falta.

## Especificación

### Función

Tres bloques que se apilan. El **inferior** sujeta el casquillo E27 y deja salir el cable. El
**central** rodea la bombilla y es translúcido. El **superior** cierra la lámpara y deja salir el
calor por ranuras. Se enciende con el interruptor del cable.

### Medidas críticas

| Medida | Valor (mm) | Tolerancia (mm) | Por qué es crítica | Estado |
| --- | --- | --- | --- | --- |
| Altura bloque inferior | 98 (placa a 38 + casquillo escondido 60) | ± 0,5 (propuesta) | La carcasa esconde el casquillo; bajo la placa, el hueco de la tuerca | ❓ propuesta mía (el boceto decía 50) |
| Altura bloque central | 102 (bombilla 90 + 12 de aire) | ± 0,5 (propuesta) | La bombilla entera queda dentro del bloque translúcido | ❓ propuesta mía (el boceto decía 100) |
| Altura bloque superior | 50 | ± 0,5 (propuesta) | Cierra la lámpara y lleva las ranuras | ✅ boceto |
| Altura total | 250 | | Suma de los tres bloques | ⚠️ depende de la bombilla y el casquillo |
| Lado largo de la planta (×3) | 110 (el boceto decía 90; el v1, 100) | ± 0,5 (propuesta) | Más separación entre la bombilla y la pared | ✅ tú ("más ancha"), ❓ valor propuesta mía |
| Lado del corte de cada esquina (×3) | 30 | ± 0,5 (propuesta) | Forma de la planta | ✅ tú |
| Pared de los bloques | 2 | | Aguanta la pared y deja pasar luz en el bloque translúcido | ✅ tú |
| Rosca del casquillo, la que atraviesa la placa | Ø 10 | agujero a `hole_diameter(10)` = 10,3 | El casquillo queda pinzado entre su cuerpo y la tuerca | ✅ tú, ✅ foto |
| Tuerca moleteada, diámetro exterior | 14 | | Hueco bajo la placa y ranura del cable | ✅ tú, ✅ foto |
| Tuerca moleteada, largo | 20 | | Cuánto hueco hay que dejar bajo la placa | ✅ tú |
| Rosca libre sobre el cuerpo | ≈ 15 | | Grosor máximo de la placa más lo que muerde la tuerca | ⚠️ foto |
| Grosor de la placa | 4 | ± 0,2 (propuesta) | Menos que la rosca libre, y aguanta el casquillo y la bombilla | ❓ propuesta mía |
| Longitud del casquillo (de la boca a la cúpula) | 60 | | Altura que ocupa dentro de la lámpara | ✅ boceto 2026-10-26; la foto antigua daba 70 y la nueva 62–66 |
| Diámetro del cuerpo del casquillo | 40 | | Hueco donde se aloja | ✅ boceto 2026-10-26; el anuncio decía 38 |
| Bombilla fuera del casquillo | 90 | | Altura del bloque central | ✅ tú, confirmado el 2026-10-26 (la foto con regla la hacía parecer más larga) |
| Ancho del globo de la bombilla | 60 | | Aire entre el globo y la pared | ✅ tú, confirmado el 2026-10-26 (el anuncio decía A70 y la foto lo hace parecer más ancho) |
| Bombilla: potencia | 15 W (anuncio) | | Calor | ❓ mira la etiqueta de la bombilla real |

La planta es un hexágono de lados alternos 110 y 30 mm. Equivale a un triángulo de 170 mm de lado
con las esquinas cortadas 30 mm. El círculo máximo que cabe dentro mide unos 98,1 mm; con paredes
de 2 mm quedan unos 94,1 mm útiles, es decir, unos 17 mm de aire a cada lado de un globo de 60 mm.

### Bombilla enroscada en el casquillo (2026-10-26)

Tu boceto y la foto con regla no coinciden del todo. La foto no se puede leer con exactitud: la
regla está sobre la mesa y la bombilla más cerca de la cámara, así que a esas cotas hay que
sumarles un 5–10 % de aumento. Por eso van como rango.

| Medida (mm) | Tu boceto | Foto con regla (rango) | README anterior |
| --- | --- | --- | --- |
| Bombilla fuera del casquillo | 90 (confirmado) | 100–108 | ≈ 105–110 ⚠️ |
| Ancho del globo | 60 (confirmado) | 67–72 | 70 (A70, anuncio) |
| Cuerpo del casquillo, de la boca a la cúpula | 60 | 62–66 | ≈ 70 ⚠️ |
| Tuerca moleteada | 20 | 18–19 | 20 ✅ |
| Diámetro del casquillo | 40 | 36–39 | 38 ⚠️ |

El v2 se diseña con las cotas de tu boceto (decidido el 2026-10-26). El ancho del globo (60) y la
bombilla fuera del casquillo (90) los confirmaste tú: la foto los hacía parecer mayores porque la
bombilla está más cerca de la cámara que la regla.

### Disposición propuesta (a confirmar)

- El bloque inferior es una **carcasa abierta por los dos lados**, con una **placa** dentro, a
  38 mm del suelo. El casquillo apoya sobre la placa por la cúpula, con su rosca de Ø 10
  atravesándola hacia abajo, y la tuerca moleteada se aprieta desde abajo. La carcasa sigue por
  encima de la placa y esconde el casquillo entero. No hay que imprimir ninguna rosca.
- La tuerca ya va montada en el cable: se desenrosca y se desliza, así que el enchufe no tiene
  que pasar por ningún agujero. Mide 20 mm de largo y Ø 14.
- **Casquillo hundido en el bloque inferior**: la placa baja hasta lo justo para alojar la tuerca
  (20) y que el cable gire hacia el corte (14 por debajo de la tuerca), más los 4 mm de placa: queda
  a 38 mm. Encima, la carcasa llega hasta la boca del casquillo (`SOCKET_SINK` = 60), así que del
  casquillo no se ve nada y la bombilla sale sola del bloque inferior.
- **Entrada del cable**: un corte de 8 mm de ancho en la cara larga del frente, desde el borde de
  abajo hasta 8 mm sobre la placa, que sigue por la placa hasta el agujero. El cable entra de lado,
  antes de bajar el casquillo (el enchufe no cabe por el agujero de Ø10,3), y queda en los 12 mm de
  abajo.
- **Bloque central de 102 mm**: abarca la bombilla (90) y 12 mm de aire sobre la punta, así que la
  bombilla entera luce a través del PLA translúcido y queda centrada en él.
- **Ventilación**: ranuras verticales en las caras del bloque superior, en la parte alta.
  Propuesta de partida: 3 mm de ancho, número y largo por decidir al ver el render.

### Encajes

| Con qué | Tipo | Holgura (`common/tolerances.py`) |
| --- | --- | --- |
| Bloque inferior con el central | A presión (primera versión): saliente que entra en el otro bloque | `CLEARANCE_PRESS` (0,1 por lado) |
| Bloque central con el superior | A presión (primera versión) | `CLEARANCE_PRESS` (0,1 por lado) |
| Rosca de Ø 10 del casquillo con la placa | Agujero pasante, la tuerca aprieta | `hole_diameter(10)` |
| Cable, con el enchufe ya moldeado | Corte vertical en la pared del frente y canal por la placa hasta el agujero | ❓ ancho = diámetro del cable + holgura |

**Antes de imprimir la lámpara, imprime la muestra de encaje**
[`../lamp-fit-sample/`](../lamp-fit-sample/README.md) (2026-10-30): dos anillos cortos con la misma
planta, pared y reborde, construidos con las funciones de este `part.py`. Dice si el reborde entra
a mano con `CLEARANCE_PRESS` y cuánta holgura deja la impresora de verdad, en una fracción del
tiempo de imprimir un bloque.

### Impresión

| | |
| --- | --- |
| **Impresora** | Bambu Lab A1, volumen 256 × 256 × 256 mm, boquilla de 0,4 mm, Bambu Studio |
| **Material** | PLA. El bloque central, PLA translúcido |
| **Orientación** | Central: de pie, como en el montaje. Superior: boca abajo (el techo en la cama), con el reborde hacia arriba. Inferior: ver "Riesgo de impresión" |
| **Soportes** | Ninguno en el central ni en el superior. El inferior, ver "Riesgo de impresión" |
| **Tamaño máximo** | Cabe: la planta de 140 × 121 mm y el bloque más alto (el inferior, 106 mm con el reborde) están dentro de 256 mm |

### Restricciones y notas

- **Solo bombilla LED.** Las ranuras del bloque superior sacan el calor.
- **Espacio para la bombilla.** El casquillo apoya sobre la placa, a 38 mm, y su boca queda a 98,
  justo en el borde de arriba del bloque inferior. La bombilla sobresale 90, así que la punta llega
  a 188; con 12 mm de aire el bloque central acaba en 200 y la lámpara mide **250 mm**. Son las cotas de tu boceto: se sustituyen midiendo con
  calibre. El globo de 60 mm cabe en la planta con unos 17 mm de aire a cada lado.
- **Calor.** No sé la potencia de la bombilla real (el anuncio decía 15 W, de una A70): en una caja
  cerrada es lo más delicado del diseño, porque el PLA se ablanda hacia 55–60 °C. Hay ranuras y
  aire a los lados, pero conviene una bombilla de menos potencia (unos 9 W o menos) o PETG. Hay que
  probarla encendida y tocar el cuerpo de la lámpara a los 15–20 minutos antes de dejarla sola.
- La corriente de red la lleva el casquillo comercial; los bloques solo lo sujetan. El cable no
  debe quedar tirando del casquillo: la ranura del bloque lo sujeta.

## Modelo v2

`part.py` genera los tres bloques por separado (STL y STEP en `exports/`, que no va a git) y el
conjunto montado. Alturas: 98 + 102 + 50 = 250 mm, planta de lado largo 110 y corte 30. Las alturas
salen de las medidas del casquillo y la bombilla (`SOCKET_LENGTH`, `BULB_OUT`, `NUT_LENGTH`...), y
`tests/test_lamp_truncated_triangle.py` comprueba que la punta queda dentro del bloque translúcido,
que la tuerca cabe bajo la placa sin tapar la ranura, que el globo tiene al menos 15 mm de aire y
que la carcasa deja sitio al casquillo.

Detalles que he decidido yo para tener un primer modelo, y que se cambian con un número en
`part.py`:

| Detalle | Valor (mm) | Parámetro |
| --- | --- | --- |
| Reborde de unión a presión | 1,2 de grosor, sobresale 8, holgura 0,1 por lado | `LIP_WALL`, `LIP_HEIGHT`, `CLEARANCE_PRESS` |
| Grosor de la placa | 4 | `PLATE` |
| Aire sobre la punta de la bombilla | 12 | `AIR_ABOVE_BULB` |
| Hueco bajo la tuerca para el giro del cable | 14 | `CABLE_DROP` |
| Entrada del cable | Corte de 8 de ancho en la cara larga del frente, hasta 8 sobre la placa, y por la placa hasta el agujero; el cable reposa en los 12 de abajo | `CABLE_SLOT_WIDTH`, `GATE_ABOVE_PLATE`, `CABLE_SLOT_HEIGHT` |
| Casquillo escondido en el bloque inferior | 60 (todo el cuerpo) | `SOCKET_SINK` |
| Ranuras de ventilación | 5 por cara larga (15 en total), 3 × 30, a 14 mm del borde del bloque superior | `SLOT_*` |
| Techo del bloque superior | 3 | `ROOF` |

La unión entre bloques es la misma en las dos juntas: un reborde fino que entra en el bloque
vecino. El bloque central es un tubo liso sin rebordes.

### Riesgo de impresión

La placa del bloque inferior cubre toda la sección (de unos 94 a 120 mm) y queda en el aire en
las dos orientaciones: con la carcasa, la placa ya no está en la cara de arriba, así que tampoco
sirve imprimir el bloque boca abajo. Hay tres salidas, a decidir al laminar: soportes de árbol bajo
la placa (no toca el modelo, pero deja rugosa la cara donde aprieta la tuerca), nervios de apoyo
bajo la placa, o una placa suelta apoyada en un resalte de la carcasa (el bloque se imprime
entonces de pie y sin soportes, a costa de una pieza y un encaje más). No lo he decidido: conviene
tomarla con la pieza delante.

## Ilustración de montaje

[`ilustracion/compuerta.mjs`](ilustracion/compuerta.mjs) dibuja el antes y el después de la entrada del cable (`artifacts/anatomy/lamp-truncated-triangle/antes-despues.html`).

[`ilustracion/build.mjs`](ilustracion/build.mjs) genera una página interactiva (`artifacts/anatomy/lamp-truncated-triangle/lamp.html`, no va a git) con la lámpara montada y los cinco pasos de montaje, en fondo oscuro y claro, para enseñarla a los compañeros. Se dibuja a partir de las medidas de esta especificación, no del CAD, y lo estimado (⚠️) o propuesto (❓) sale marcado como provisional en la propia página. Se regenera con `node projects/lamp-truncated-triangle/ilustracion/build.mjs` (necesita la skill `anatomy`: `npx skills experimental_install`).

## Preguntas abiertas

1. **Revisa los renders** (`python scripts\render.py lamp-truncated-triangle`, o el visor con
   `scripts\view.py lamp-truncated-triangle`): forma de la planta, las ranuras y la ranura del
   cable.
2. **Ancho real del cable** con calibre: la ranura es de 8 mm y es una suposición.
3. ✅ **Bombilla fuera del casquillo y ancho del globo**: confirmados el 2026-10-26, 90 y 60 mm. La
   foto con regla daba algo más por estar la bombilla más cerca de la cámara.
4. **Bombilla de 5 W**: ¿la compras? Reduce el calor y deja de ser un problema para el PLA.
5. ✅ **El enchufe no cabía por el agujero de la placa** (detectado el 2026-10-26 al dibujar el montaje): el casquillo se baja desde arriba y su cable va pegado a la rosca, así que el enchufe moldeado tendría que haber pasado por el agujero de Ø10,3 antes que la rosca. El v2 abre un corte de 8 mm desde la pared del frente hasta el agujero: el cable entra de lado y el casquillo baja después (dibujo en `antes-despues.html`).
6. ✅ **La punta de la bombilla quedaba en el bloque opaco** (detectado el 2026-10-26): con la bombilla A70 el globo caía a caballo entre el bloque translúcido y el superior. El v2 lo resuelve con las medidas de tu boceto: la punta llega a 188 y el bloque central acaba en 200.
7. **El casquillo apoya por la cúpula** (visto en la foto con regla): el cuerpo termina en una cúpula, no en una base plana, así que sobre la placa solo toca el cuello de la rosca y la tuerca lo aprieta contra ella. El modelo no hace asiento para la cúpula. Si al imprimir el casquillo baila o se inclina, la placa llevará un asiento cónico, que además lo bajaría otros 10–12 mm.
8. **Giro del cable bajo la tuerca**: dejo 14 mm entre el fondo de la tuerca y el suelo del bloque para que el cable (Ø6, suposición) gire hacia la ranura. Pruébalo con el cable real: si no gira bien, `CABLE_DROP` sube y el bloque inferior crece lo mismo.
9. **Muestra de encaje** (2026-10-30): imprime y mide `../lamp-fit-sample/` antes que los bloques.
   Si la holgura real no da ajuste a presión, `CLEARANCE_PRESS` se cambia con el probe
   `fit-calibration` y los tres bloques salen corregidos solos.

## Impresiones

| Fecha | Commit | Material | Medido | Resultado |
| --- | --- | --- | --- | --- |
| | | | | |

## Iteraciones con IA

Registro para el probe `docs/probes/ai-cad-workflow.md`. Una fila por cada vez que hubo que
corregir el script.

| # | Qué se pidió o corrigió | Qué estaba mal | Minutos humanos |
| --- | --- | --- | --- |
| 1 | Especificación a partir del boceto y las fotos del casquillo | Faltaban datos del casquillo (rosca, medidas) y la forma de unión | |
| 2 | Corregir la especificación con las fotos de la rosca y la tuerca | Había descartado la tuerca desde abajo por error: la tuerca ya va en el cable | |
| 3 | Incluir la bombilla básica, las ranuras y las medidas del casquillo | La bombilla A60 no cabe con las alturas del boceto; el Ø 14 era la tuerca, no una rosca | |
| 4 | Fijar la bombilla A70 (Ø 70 × 130, 15 W) | Con ella la lámpara mide ≈ 245 mm, no 200; 15 W es mucho calor para PLA en caja cerrada | |
| 5 | Planta más grande, tuerca de 20 mm, pared de 2 mm, Bambu A1 | Alargar el bloque superior dejaba el globo de la bombilla en un bloque opaco: la altura extra va al bloque central | |
| 6 | Primer modelo `part.py` con los tres bloques | Construyó a la primera y pasó los tests; sin imprimir todavía. Previsto desde el diseño: el reborde se funde con la pared (con la holgura de 0,1 mm solo, quedaría suelto) y la placa puede necesitar soportes | |
| 7 | Medidas de la bombilla enroscada (boceto y foto con regla); bajar el casquillo y ensanchar la planta | Las cotas del boceto y de la foto difieren hasta un 10 % y el boceto da una bombilla más pequeña que la del anuncio (A70): se rediseñó con las del boceto. El v1 dejaba la punta en el bloque opaco | |
| 8 | Modelo v2: placa a 38 mm, central de 162, planta de lado 110 | Las alturas pasan a salir de las medidas del casquillo y la bombilla, con tests; en el v1 eran parámetros independientes de lo que alojan | |
| 9 | Entrada del cable de lado (opción 1): corte vertical en la pared del frente, canal por la placa hasta el agujero y hueco en el reborde | El v1 y el v2 inicial pedían pasar el enchufe por un agujero de Ø10,3: no se vio hasta dibujar el montaje | |
| 10 | El casquillo, escondido en el bloque inferior: la carcasa sube hasta la boca del casquillo y la junta con el bloque translúcido sube con ella (98 + 102 + 50) | La bombilla estaba alta respecto al bloque translúcido y el casquillo negro se veía dentro; ahora el bloque inferior lo esconde y la bombilla queda centrada | |
