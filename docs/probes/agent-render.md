---
# Ficha del probe. La lee /project-audit desde shared-standard; mantenerla al día con el cuerpo.
id: agent-render
title: Cómo ve el agente la pieza
question: >-
  ¿Qué método de render deja a Claude describir correctamente la geometría de una pieza, sin
  dependencias pesadas y en menos de 10 s?
status: medido
started: 2026-10-23
decided: 2026-10-24
verdict: adoptar
evidence: A
headline: >-
  A (aristas + Pillow) y B (pyvista) aciertan 15/15 rasgos con 0 alucinaciones; gana A por
  0 dependencias nuevas y < 1 s por pieza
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

Primera versión el 2026-10-23; concretada el 2026-10-24, **antes de generar ningún render**: se
fijaron las piezas, la lista de rasgos, los umbrales y el protocolo de evaluación, que en la
primera versión quedaban como "describir bien".

**Método válido** = cumple las tres condiciones a la vez:

1. **Acierto ≥ 13 de 15 rasgos** de la [lista fija](#rasgos-que-se-puntúan), sumando las 3 piezas.
2. **Como mucho 1 alucinación** en total: un rasgo afirmado que la pieza no tiene (un agujero que
   no existe, un redondeo donde hay chaflán…).
3. **Ningún fallo en los rasgos de defecto** (marcados ⚠): son asimetrías deliberadas, del tipo
   de error que el render tiene que hacer visible. Un método que no las ve no sirve para iterar
   aunque acierte lo demás.

**Regla de elección**, por orden:

- Entre los métodos válidos, se adopta **el que menos dependencias nuevas añade**; si empatan, el
  más rápido. Una diferencia de 1 rasgo no se considera mejor resultado (la muestra es de 15).
- Si el método válido pasa de **10 s por pieza** (mediana, 4 vistas), se adopta igual si es el
  único válido y se anota el coste; si hay otro válido por debajo de 10 s, gana ese.
- Si **ninguno es válido** → se adopta el de más rasgos acertados como provisional, el veredicto
  queda en *condicional* y la fase 1 no se cierra con él: se revisa la iluminación, el número de
  vistas o la resolución antes de pasar a la alternativa C.

**Orden de prueba**: A y B se prueban siempre. C (visor + captura del navegador) solo si ni A ni
B son válidos: es la más pesada (servidor, navegador automatizado) y la regla de elección la
descartaría frente a cualquier otra válida.

## Montaje

| | |
| --- | --- |
| **Datos** | 3 piezas, definidas en el harness (son fixtures del probe, no piezas de `projects/`): `example-box` tal cual, `bracket` (escuadra con agujeros en dos caras) y `flanged-bushing` (buje con brida, curvas y un plano) |
| **Vistas** | 4 PNG por pieza, 800 × 800 px, fondo blanco: isométrica, frontal (desde −Y), superior (desde +Z) y lateral (desde +X). Mismas cámaras en todos los métodos |
| **Máquina** | Equipo local, Windows 11 |
| **Versiones** | build123d 0.13.0, Python 3.14, Pillow 13.0.0 |
| **Alternativas** | **A** Proyección de aristas de build123d (`project_to_viewport`, visibles continuas y ocultas discontinuas) dibujada a PNG con Pillow · **B** Malla sombreada con VTK/pyvista sin pantalla, con aristas marcadas · **C** visor `ocp_viewer` + captura del navegador |

La alternativa A sustituye a "`ExportSVG` → PNG" de la primera versión: rasterizar SVG en Windows
exige la DLL nativa de cairo (`cairosvg`), y dibujar directamente las aristas proyectadas da la
misma información sin esa dependencia. Pillow ya está en el venv (llega con `ocp_vscode`); si A
gana, se fija en `requirements.txt`, pero no se cuenta como dependencia nueva.

### Rasgos que se puntúan

Escritos antes de renderizar. Un rasgo cuenta como acertado solo si la descripción lo afirma de
forma explícita y correcta; si no lo menciona, o lo dice de forma ambigua, es fallo.

| Pieza | # | Rasgo |
| --- | --- | --- |
| `example-box` | 1 | Prisma rectangular, más largo que ancho y más ancho que alto |
| | 2 | Un agujero pasante vertical (de arriba abajo) |
| | 3 | El agujero está centrado en la cara superior |
| | 4 | Chaflán (no redondeo) en todas las aristas, también las verticales |
| | 5 | Ningún otro agujero, rebaje ni saliente |
| `bracket` | 6 | Escuadra en L: base horizontal y pared vertical perpendicular, en un borde de la base |
| | 7 | Dos agujeros pasantes verticales en la base |
| | 8 | Un agujero pasante horizontal en la pared, que la atraviesa en su espesor |
| | 9 | ⚠ El agujero de la pared está descentrado hacia uno de los extremos |
| | 10 | Un nervio triangular de refuerzo en el rincón entre base y pared |
| `flanged-bushing` | 11 | Pieza de revolución: cilindro sobre una brida de mayor diámetro |
| | 12 | Agujero central pasante a lo largo del eje |
| | 13 | Cuatro agujeros pasantes en la brida, repartidos a 90° |
| | 14 | Redondeo cóncavo en la unión entre cilindro y brida |
| | 15 | ⚠ Una cara plana (rebaje en D) en un lado del cilindro |

### Protocolo de evaluación

Quien diseña las piezas sabe qué hay en ellas, así que no puede evaluar sus renders. Cada método
lo evalúa **un agente nuevo, sin contexto**, que solo lee los 12 PNG de ese método (un agente por
método, para que lo visto con uno no ayude con otro). Recibe siempre este mismo texto:

> Estas son 4 vistas (isométrica, frontal, superior, lateral) de cada una de 3 piezas mecánicas
> para impresión 3D. Lee solo los ficheros PNG indicados, ningún otro fichero del repositorio.
> Para cada pieza describe su geometría con todo el detalle que puedas: forma general y
> proporciones, cada agujero (pasante o ciego, dirección, posición, si está centrado), aristas
> (vivas, chaflán o redondeo), nervios, rebajes, caras planas y simetrías o asimetrías. Si no
> estás seguro de algo, dilo.

La descripción se puntúa contra la tabla de rasgos y se guarda en `artifacts/` junto con los
renders.

## Métricas

- **Rasgos acertados** (de 15), **alucinaciones** y **rasgos ⚠ fallados**, según el protocolo.
- **Segundos por pieza**: tiempo de generar las 4 vistas a partir del sólido ya construido, sin
  contar el arranque de Python ni los imports. Mediana de 3 ejecuciones.
- **Dependencias nuevas**: paquetes que habría que añadir a `requirements.txt` y no están ya en
  el venv.

## Resultados

| Alternativa | Rasgos acertados | Alucinaciones | ⚠ fallados | Segundos / pieza | Dependencias nuevas |
| --- | --- | --- | --- | --- | --- |
| A · aristas + Pillow | **15 / 15** | 0 | 0 | 0.27 · 0.39 · 0.76 | 0 (Pillow ya está; se fijaría) |
| B · pyvista sombreado | **15 / 15** | 0 | 0 | 0.77 · 0.65 · 0.88 | 2 directas (`pyvista`, `vtk` 9.7.1), 19 paquetes con las transitivas |
| C · visor + navegador | no se probó | | | | |

Ejecución `20261024_101304` (2026-10-24). Los tiempos van en el orden `example-box` · `bracket` ·
`flanged-bushing`. Antes de evaluar, el diseñador miró 3 PNG (A y B de `bracket` iso, B de
`flanged-bushing` superior) solo para comprobar que el harness dibujaba algo correcto; eso no
cuenta como evaluación.

La evaluación se hizo el 2026-10-24 con un agente sin contexto por método (Claude Opus 5.5, el
mismo modelo que diseñará las piezas). Para que las rutas no delataran las piezas, los PNG se
copiaron a nombres neutros (`set-1`/`set-2`, `pieza-1/2/3`); la clave está en `blind-key.txt`.
Las dos descripciones, copiadas tal cual, están en `a/description.md` y `b/description.md`.

## Lo que dice

1. **Los dos métodos ven todo: 15 de 15 rasgos y 0 alucinaciones cada uno**, incluidos los dos
   rasgos ⚠. Además, los dos agentes dan, sin que se les pida, medidas que coinciden con el modelo
   a ±0.5 mm una vez supuesta la escala: el nervio de 12 × 12 × 4 mm, el agujero de la pared a
   12 mm del extremo y a 21 mm de altura, y el plano en D a 7 mm del eje, que acaba a 6 mm de la
   brida.
2. **Las líneas ocultas de A aportan lo que en B solo se deduce.** En A, que un agujero es
   pasante se lee en las líneas discontinuas de las vistas frontal y lateral. En B se deduce de
   que se ve el fondo blanco en la vista superior.
3. **B mete ruido que el agente tiene que descartar.** Su agente señaló "puntitos negros" en las
   siluetas y líneas de costura en los cilindros, y los tomó por artefactos del render. Esta vez
   no le confundieron, pero son una fuente posible de alucinaciones que A no tiene.
4. **El tiempo no decide**: los dos métodos tardan menos de 1 s por pieza, diez veces por debajo
   del límite.

## Hipótesis

- Con piezas prismáticas y de revolución, unas aristas bien proyectadas dan toda la información
  y el sombreado no añade nada. **La refutaría**: una pieza con superficies de forma libre
  (lofts, barridos) en la que A falle un rasgo que B acierte.
- A escala mal con piezas de muchas aristas: las líneas ocultas se superponen y la vista se
  vuelve ilegible. **La refutaría**: una pieza de más de ~200 aristas que A siga describiendo bien.

## Decisión (2026-10-24)

**Se adopta A**: aristas proyectadas con build123d y dibujadas con Pillow. Visibles en trazo
continuo y ocultas en discontinuo, 4 vistas de 800 px con la misma escala en todas. Es la base
de `scripts/render.py`. A y B empatan en acierto; por la regla escrita antes de medir, gana el
que menos dependencias añade: A añade 0 y B añade 19 paquetes. C no se probó porque A y B fueron
válidos.

**Lo que la reabriría:** una pieza real de las fases 3 o 4 en la que el agente, mirando los
renders de A, no vea un rasgo de su especificación, sobre todo en superficies curvas de forma
libre. En ese caso se repite este probe con esa pieza, añadiendo B.

## Cómo repetir

```bash
python scripts/probes/agent-render.py
```

El método B necesita `pip install pyvista`, que no está en `requirements.txt`. La salida cruda
queda en `artifacts/probes/agent-render/<AAAAMMDD_HHMMSS>/`. La evaluación no la hace el
harness: se repite con el protocolo de arriba, un agente nuevo por método.

## Límites

- **Una evaluación por método**: no mide la variabilidad del modelo. Con 15 de 15 en los dos,
  el margen hasta el umbral (13) es de 2 rasgos.
- **Tres piezas sencillas**, de 13 a 27 caras cada una. No dice nada de piezas con muchas aristas
  ni de superficies de forma libre (ver Hipótesis).
- **Los rasgos no puntúan medidas**: un agente puede acertar la forma y equivocarse en un
  milímetro. Las medidas críticas las comprueba el helper de medidas de la fase 1, no el render.
- **Los dos agentes midieron píxeles**: el de B lo hizo con un script de Pillow sobre los mismos
  PNG, sin leer otros ficheros. Esto no rompe el protocolo, pero significa que el acierto mide
  "agente con herramientas + PNG", no solo "mirar".
