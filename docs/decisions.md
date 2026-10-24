# Decisiones

Una entrada por cada decisión en la que había alternativas. Se anota cuando se toma. Si una
decisión cambia, no se borra: se añade la nueva y se enlaza la anterior.

Si la decisión se tomó midiendo, el detalle está en `docs/probes/` y aquí basta con enlazarlo.

| Fecha | Decisión | Alternativas | Por qué | Qué la reabriría | Evidencia |
| --- | --- | --- | --- | --- | --- |
| 2026-10-23 | CAD como código con build123d | CadQuery · OpenSCAD · Fusion 360 a mano | Python normal (un LLM lo escribe bien y se testea con pytest); núcleo B-rep de OpenCascade, así que exporta STEP además de STL; API más moderna que CadQuery sobre el mismo núcleo. OpenSCAD solo genera mallas y su lenguaje es propio | El probe `ai-cad-workflow` (fase 4) muestra que otro lenguaje necesita claramente menos iteraciones para la misma especificación | C |
| 2026-10-23 | Venv con Python 3.14 y `requirements.txt` fijado; `pyproject.toml` solo para configurar herramientas | uv con paquete instalable · conda | Es un repo de scripts, no una librería que se instale; build123d 0.13 llega hasta 3.14 | Que `common/` se quiera usar desde otro repo, o hagan falta varios entornos | C |
| 2026-10-23 | Exportar siempre STEP y STL; malla STL a 0.01 mm y 0.1 rad | Solo STL · 3MF | STEP conserva la geometría exacta para reabrirla en cualquier CAD; STL es lo que lee cualquier laminador. 3MF no aporta nada mientras no haya varias piezas o colores por placa | Imprimir varias piezas o materiales por placa desde el repo | C |
| 2026-10-23 | Una carpeta por pieza con un README de especificación (medidas críticas, encajes, impresión) escrito antes del código | Solo el script con comentarios | La especificación es a la vez el prompt para el LLM y el criterio de aceptación con calibre; sin ella no se puede medir si la IA acertó | Que la especificación acabe duplicando el script en piezas triviales | C |
| 2026-10-23 | Seguir el estándar de proyectos de shared-standard (security, tests-python, probes) | Estructura propia | Misma forma en todos los repos; la auditoría de shared-standard lo puede leer. `probes` porque las tolerancias y la elección de enfoque de IA se deciden midiendo | Que el estándar estorbe más de lo que ayuda en este proyecto | `shared-standard/README.md` |
| 2026-10-23 | Repo privado y fuera del portfolio público de shared-standard; sí en el panel de control interno | Publicarlo desde el principio | Decisión del usuario: no hay piezas que enseñar todavía | Fase 3 cerrada y el usuario lo pide | C |
| 2026-10-24 | Render para el agente: aristas proyectadas con build123d (visibles y ocultas) dibujadas a PNG con Pillow, 4 vistas | Malla sombreada con VTK/pyvista · visor `ocp_viewer` + captura del navegador | Empata con pyvista (15/15 rasgos, 0 alucinaciones, evaluación ciega) y no añade dependencias, frente a 19 paquetes; < 1 s por pieza | Una pieza real cuyo rasgo no se vea en los renders, sobre todo en superficies de forma libre | A · [agent-render](probes/agent-render.md) |
| 2026-10-24 | El boceto de una pieza se guarda en git, en su carpeta (`boceto.jpg`) | En `artifacts/`, fuera de git · no guardarlo | Es la entrada de la especificación, no salida: sin él no se puede revisar si Claude la interpretó bien, y el probe `ai-cad-workflow` necesita saber de qué partió cada pieza | Que los bocetos pesen tanto que engorden el repo (más de ~2 MB cada uno) | C |

**Evidencia**: A medido (enlazar el probe) · B observado · C criterio.
