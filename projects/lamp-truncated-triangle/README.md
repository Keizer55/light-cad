# Lámpara de triángulo truncado

> Lámpara de sobremesa en tres bloques apilados, con un casquillo E27 de cable dentro. El
> cuerpo central es de PLA translúcido para que se vea la luz.

| | |
| --- | --- |
| **Estado** | 🚧 modelo v1 hecho el 2026-10-25 (3 bloques que construyen y pasan los tests); pendiente de tu revisión y de imprimir |
| **Diseño** | IA (Claude + build123d) |
| **Script** | [`part.py`](part.py) |

## Boceto

[`boceto.jpg`](boceto.jpg): dibujo a mano con la lámpara en tres bloques (5 + 10 + 5 cm), el cable
saliendo por el bloque inferior y la planta, un triángulo equilátero truncado.

Fotos del casquillo real, que es lo que hay que sujetar:

- [`foto-casquillo-rosca.jpg`](foto-casquillo-rosca.jpg): el casquillo con su rosca fina en el
  extremo del cable y la tuerca moleteada que se enrosca en ella.
- [`foto-casquillo-regla.jpg`](foto-casquillo-regla.jpg): el casquillo junto a una regla.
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
| Altura bloque inferior | 50 | ± 0,5 (propuesta) | Hueco de la tuerca bajo la placa | ✅ boceto |
| Altura bloque central | ≈ 145 (el boceto decía 100) | ± 0,5 (propuesta) | La bombilla entera queda dentro del bloque translúcido | ❓ propuesta mía |
| Altura bloque superior | 50 | ± 0,5 (propuesta) | Aloja la punta de la bombilla y las ranuras | ✅ boceto |
| Altura total | ≈ 245 | | Que quepa la bombilla A70; ver "Espacio para la bombilla" | ⚠️ estimada |
| Lado largo de la planta (×3) | 100 (el boceto decía 90) | ± 0,5 (propuesta) | Más separación entre la bombilla y la pared | ✅ tú ("más grande"), ❓ valor propuesta mía |
| Lado del corte de cada esquina (×3) | 30 | ± 0,5 (propuesta) | Forma de la planta | ✅ tú |
| Pared de los bloques | 2 | | Aguanta la pared y deja pasar luz en el bloque translúcido | ✅ tú |
| Rosca del casquillo, la que atraviesa la placa | Ø 10 | agujero a `hole_diameter(10)` = 10,3 | El casquillo queda pinzado entre su cuerpo y la tuerca | ✅ tú, ✅ foto |
| Tuerca moleteada, diámetro exterior | 14 | | Hueco bajo la placa y ranura del cable | ✅ tú, ✅ foto |
| Tuerca moleteada, largo | 20 | | Cuánto hueco hay que dejar bajo la placa | ✅ tú |
| Rosca libre sobre el cuerpo | ≈ 15 | | Grosor máximo de la placa más lo que muerde la tuerca | ⚠️ foto |
| Grosor de la placa | 4 | ± 0,2 (propuesta) | Menos que la rosca libre, y aguanta el casquillo y la bombilla | ❓ propuesta mía |
| Longitud del casquillo (sin la rosca) | ≈ 70 | | Altura que ocupa dentro de la lámpara | ✅ tú, ⚠️ foto (7,0–7,1 cm con la regla) |
| Diámetro del cuerpo del casquillo | 38 | | Hueco donde se aloja | ✅ tú (el del anuncio), ⚠️ sin calibre |
| Bombilla | E27, A70: Ø 70 × 130, 15 W, RGB wifi | | Altura total y calor | ✅ tú (anuncio) |
| Bombilla fuera del casquillo | ≈ 105–110 | | Altura total | ⚠️ estimada: 130 menos 20–25 mm de casquillo E27 |

La planta es un hexágono de lados alternos 100 y 30 mm. Equivale a un triángulo de 160 mm de lado
con las esquinas cortadas 30 mm. El círculo máximo que cabe dentro mide unos 92,4 mm; con paredes
de 2 mm quedan unos 88,4 mm útiles, es decir, unos 9 mm de aire a cada lado de la bombilla.

### Disposición propuesta (a confirmar)

- El bloque inferior es una caja hueca **abierta por abajo**, con una **placa** en su cara
  superior. El casquillo apoya sobre la placa, con su rosca de Ø 10 atravesándola hacia abajo, y
  la tuerca moleteada se aprieta desde dentro de la caja. No hay que imprimir ninguna rosca.
- La tuerca ya va montada en el cable: se desenrosca y se desliza, así que el enchufe no tiene
  que pasar por ningún agujero. Mide 20 mm de largo y Ø 14: bajo la placa sobra sitio en los 50 mm
  del bloque.
- El cable sale por una **ranura abierta** en el borde inferior del bloque, como en el boceto.
- **Bloque central más alto que en el boceto (≈ 145)**: con la bombilla A70 el globo queda casi
  entero por encima de los 100 mm del boceto. Si el bloque translúcido es el de 100, la luz
  brillaría sobre todo a través del bloque superior, que es opaco.
- **Ventilación**: ranuras verticales en las caras del bloque superior, en la parte alta.
  Propuesta de partida: 3 mm de ancho, número y largo por decidir al ver el render.

### Encajes

| Con qué | Tipo | Holgura (`common/tolerances.py`) |
| --- | --- | --- |
| Bloque inferior con el central | A presión (primera versión): saliente que entra en el otro bloque | `CLEARANCE_PRESS` (0,1 por lado) |
| Bloque central con el superior | A presión (primera versión) | `CLEARANCE_PRESS` (0,1 por lado) |
| Rosca de Ø 10 del casquillo con la placa | Agujero pasante, la tuerca aprieta | `hole_diameter(10)` |
| Cable, con el enchufe ya moldeado | Ranura abierta en el borde inferior | ❓ ancho = diámetro del cable + holgura |

### Impresión

| | |
| --- | --- |
| **Impresora** | Bambu Lab A1, volumen 256 × 256 × 256 mm, boquilla de 0,4 mm, Bambu Studio |
| **Material** | PLA. El bloque central, PLA translúcido |
| **Orientación** | Central: de pie, como en el montaje. Superior: boca abajo (el techo en la cama), con el reborde hacia arriba. Inferior: ver "Riesgo de impresión" |
| **Soportes** | Ninguno en el central ni en el superior. El inferior, ver "Riesgo de impresión" |
| **Tamaño máximo** | Cabe: la planta de 160 mm de lado y el bloque más alto (≈ 145 mm) están dentro de 256 mm |

### Restricciones y notas

- **Solo bombilla LED.** Las ranuras del bloque superior sacan el calor.
- **Espacio para la bombilla.** El casquillo apoya sobre la placa, a 50 mm, y llega a unos 120. Un
  casquillo E27 mide unos 25–27 mm de largo (catálogo Philips/Vitrite, orientativo), así que de la
  A70 de 130 mm sobresalen unos 105–110. La punta queda a unos 230 mm; con 10 mm de aire y 3 mm de
  tapa, la lámpara mide **unos 245 mm**, no los 200 del boceto. Son cuentas estimadas: se
  sustituyen midiendo con la bombilla puesta. La A70 cabe en la planta (Ø 70 en unos 88 mm útiles).
- **Calor.** Una bombilla de 15 W en una caja cerrada es lo más delicado del diseño: el PLA se
  ablanda hacia 55–60 °C. Hemos ampliado la planta (unos 9 mm de aire a cada lado) y habrá
  ranuras, pero conviene una bombilla de menos potencia (unos 9 W o menos) o PETG. Hay que probarla
  encendida y tocar el cuerpo de la lámpara a los 15–20 minutos antes de dejarla sola.
- La corriente de red la lleva el casquillo comercial; los bloques solo lo sujetan. El cable no
  debe quedar tirando del casquillo: la ranura del bloque lo sujeta.

## Modelo v1

`part.py` genera los tres bloques por separado (STL y STEP en `exports/`, que no va a git) y el
conjunto montado. Alturas confirmadas: 50 + 145 + 50 = 245 mm, planta de lado largo 100 y corte
30. Los 5 W son una posibilidad tuya: el diseño sirve para cualquier bombilla de hasta Ø 70 y
130 mm.

Detalles que he decidido yo para tener un primer modelo, y que se cambian con un número en
`part.py`:

| Detalle | Valor (mm) | Parámetro |
| --- | --- | --- |
| Reborde de unión a presión | 1,2 de grosor, sobresale 8, holgura 0,1 por lado | `LIP_WALL`, `LIP_HEIGHT`, `CLEARANCE_PRESS` |
| Grosor de la placa | 4 | `PLATE` |
| Ranura del cable | 8 de ancho × 12 de alto, en la cara larga del frente | `CABLE_SLOT_WIDTH`, `CABLE_SLOT_HEIGHT` |
| Ranuras de ventilación | 5 por cara larga (15 en total), 3 × 30, a 14 mm del borde del bloque superior | `SLOT_*` |
| Techo del bloque superior | 3 | `ROOF` |

La unión entre bloques es la misma en las dos juntas: un reborde fino que entra en el bloque
vecino. El bloque central es un tubo liso sin rebordes.

### Riesgo de impresión

La placa del bloque inferior cubre toda la sección (unos 88 mm de lado) y queda en el aire si el
bloque se imprime con el borde abierto en la cama. Hay dos salidas, a decidir al laminar: soportes
de árbol bajo la placa, o cambiar el modelo por una placa con tres brazos. No lo he hecho porque
es una decisión de impresión que conviene tomar con la pieza delante.

## Ilustración de montaje

[`ilustracion/build.mjs`](ilustracion/build.mjs) genera una página interactiva (`artifacts/anatomy/lamp-truncated-triangle/lamp.html`, no va a git) con la lámpara montada y los cinco pasos de montaje, en fondo oscuro y claro, para enseñarla a los compañeros. Se dibuja a partir de las medidas de esta especificación, no del CAD, y lo estimado (⚠️) o propuesto (❓) sale marcado como provisional en la propia página. Se regenera con `node projects/lamp-truncated-triangle/ilustracion/build.mjs` (necesita la skill `anatomy`: `npx skills experimental_install`).

## Preguntas abiertas

1. **Revisa los renders** (`python scripts\render.py lamp-truncated-triangle`, o el visor con
   `scripts\view.py lamp-truncated-triangle`): forma de la planta, las ranuras y la ranura del
   cable.
2. **Ancho real del cable** con calibre: la ranura es de 8 mm y es una suposición.
3. **Altura real de la bombilla sobre el casquillo**, cuando tengas la bombilla: enróscala y mide
   de la boca del casquillo a la punta. Trabajo con 110 mm.
4. **Bombilla de 5 W**: ¿la compras? Reduce el calor y deja de ser un problema para el PLA.
5. **El enchufe no cabe por el agujero de la placa** (detectado el 2026-10-26 al dibujar el montaje): el casquillo se baja desde arriba y su cable ya va pegado a la rosca, así que el cable con el enchufe moldeado tendría que pasar por el agujero de Ø10,3 antes que la rosca. Opciones: una ranura en la placa que llegue desde el borde hasta el agujero, o comprobar si el casquillo real se puede desmontar y sacar el cable.
6. **La punta de la bombilla queda en el bloque opaco** (detectado el 2026-10-26): con la bombilla a ≈ 228 mm y el bloque central acabando en 195, el globo (su parte más ancha, a ≈ 193 mm) queda a caballo entre el bloque translúcido y el superior. Para que luzca entera a través del PLA translúcido, el central debería acabar hacia 230 mm (≈ 180 de alto).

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
