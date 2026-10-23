# <Nombre de la pieza>

> <Una línea: qué es y dónde se usa.>

| | |
| --- | --- |
| **Estado** | 🔲 especificación · 🚧 modelando · 🖨️ impresa · ✅ en uso |
| **Diseño** | IA (Claude + build123d) · a mano |
| **Script** | [`part.py`](part.py) |

## Especificación

Se escribe **antes** del código. Es lo que se le da al LLM y lo que se mide con el calibre.

### Función

<Qué tiene que hacer la pieza, con qué otras piezas u objetos convive.>

### Medidas críticas

| Medida | Valor (mm) | Tolerancia (mm) | Por qué es crítica |
| --- | --- | --- | --- |
| | | ± | |

### Encajes

| Con qué | Tipo | Holgura (`common/tolerances.py`) |
| --- | --- | --- |
| | presión · deslizante · libre | `CLEARANCE_…` |

### Impresión

| | |
| --- | --- |
| **Material** | |
| **Orientación** | <qué cara apoya en la cama> |
| **Soportes** | sin soportes (preferible) · <dónde> |
| **Tamaño máximo** | <volumen de la cama, de `docs/printer.md`> |

## Impresiones

| Fecha | Commit | Material | Medido | Resultado |
| --- | --- | --- | --- | --- |
| | | | | |

## Iteraciones con IA

Registro para el probe `docs/probes/ai-cad-workflow.md`. Una fila por cada vez que hubo que
corregir el script.

| # | Qué se pidió o corrigió | Qué estaba mal | Minutos humanos |
| --- | --- | --- | --- |
| 1 | | | |
