# Qué aprendimos de 2.648 registros públicos

Una convocatoria dice quién puede aplicar. Un formulario muestra qué hace falta preparar. Una propuesta compartida por su autor muestra cómo respondió una persona en una edición concreta. El corpus conserva esa distinción. La cola operativa del agente se alimenta del [catálogo del hackathon](https://thefoundersdegree.com/hackathon/oportunidades.json).

## De dónde salen los registros

| Fuente | Registros únicos | Qué analizamos y qué se puede reutilizar |
|---|---:|---|
| [Grants.gov Search2](https://grants.gov/api/common/search2) | 2.000 convocatorias | Identificadores, agencias, fechas y estado. Tomamos las 2.000 aperturas más recientes de la consulta hasta el 9 de diciembre de 2026. Publicamos hechos y metadatos. Los anexos y sus derechos quedan en el organismo de origen. |
| [Minciencias](https://minciencias.gov.co/convocatorias/todas) | 100 convocatorias | Enlaces oficiales distintos y año de apertura de las primeras 20 páginas en el orden del directorio. Incluye histórico colombiano. Los términos, fechas vigentes y licencias de documentos se consultan por convocatoria. |
| [Open Grants](https://www.ogrants.org/reuse) | 546 postulaciones compartidas | Del índice de 552 registros conservamos los que tienen enlace y título, agrupando duplicados por financiador, título, año y autor. Guardamos identificadores derivados y resultados declarados. Los metadatos son CC0; los PDF alojados allí son CC BY 4.0 y los enlaces externos tienen condiciones propias. |
| [Fondo de Innovación para el Desarrollo](https://fundinnovation.dev/en/launch-project) | 1 formulario + 1 plantilla | Verificamos la descarga del Word oficial y del presupuesto por actividad. Publicamos los enlaces. La edición consultada del Word es de septiembre de 2026. |

Los países de las fuentes y la elegibilidad de una empresa colombiana son datos distintos. Aquí hay 100 convocatorias colombianas; las 2.000 oportunidades de EE. UU. no se presentan como aplicables en Colombia. Los 546 registros de postulaciones cuentan entradas del archivo. El análisis de documentos completos se limita a la muestra identificada abajo.

## Qué cambió en el agente

- **Plazos.** Entre los 2.000 registros de Grants.gov, 335 carecían de fecha de cierre. Entre los que traían fechas utilizables, la mediana entre apertura y cierre fue de 40 días. Había 433 ventanas de 30 días o menos. Al encontrar una fecha ausente, el agente debe verificar el aviso del proveedor antes de interpretar que la ventanilla permanece abierta. [Recuento y checksum](counts.json)
- **Evidencia para un borrador.** Dentro de Open Grants leímos las seis propuestas PDF alojadas en el propio archivo y clasificadas como software de investigación, historia o educación escolar. Las seis mencionan presupuesto, tres mencionan calendario o hitos, tres entregables y tres evaluación. Son señales léxicas en inglés; un apartado con otro nombre puede pasar inadvertido. En la ficha FID esto se traduce en una acción concreta y respaldada por el propio FID: abrir su **plantilla de presupuesto por actividad** al definir el piloto. Cada otro programa conserva sus propias preguntas. [Análisis reproducible](proposal-signals.py) · [Resultados por identificador](proposal-signals.json) · [Formulario y presupuesto oficiales](https://fundinnovation.dev/en/launch-project)
- **Sesgo de selección.** Open Grants recoge propuestas que la gente eligió compartir. De 546, 440 declaran financiación completa, una financiación parcial, 86 un resultado sin financiación y 19 carecen de resultado interpretable. Inferir con esa proporción la probabilidad de éxito de una startup produciría una cifra engañosa. [Registros mínimos](records.csv)
- **Ahorro aprovechable.** La FAQ de Cloudflare fija un límite de US$2.500 para R2 en el nivel autofinanciado y excluye Workers AI para nuevas startups desde diciembre. Para una empresa que preveía gastar US$400 mensuales en R2 durante un año, la cifra útil es hasta US$2.500. Para una que busca exclusivamente inferencia en Workers AI, esa vía cubre US$0 de ese gasto. [Fuente oficial](https://www.cloudflare.com/startups/)
- **Qué aporta la comunidad.** Una startup que ya había recibido saldo de Google Cloud preguntó si pagaría sus facturas de Workspace. El hilo sirve para añadir una pregunta al diagnóstico: «¿Qué producto y qué cuenta aparecen en la factura?». Los términos de Google determinan la cobertura. [Experiencia publicada en julio de 2024](https://discuss.google.dev/t/google-cloud-credits/160715) · [FAQ oficial](https://cloud.google.com/startup/faq)

El [índice de evidencia](program-evidence.json) separa reglas del proveedor, soporte oficial y experiencias de comunidad. Cada entrada indica la acción, su fuente, alcance y fecha de verificación. El agente puede recuperar una entrada pertinente y contrastarla con los términos actuales. Antes de publicar una recomendación exigimos que cambie algo comprobable en la elección, en los campos del formulario o en el seguimiento. Los motivos que un proveedor no haya comunicado y las experiencias privadas de una startup permanecen fuera de las reglas públicas.

## Qué herramientas comparamos

| Herramienta | Qué resuelve | Decisión para TFD |
|---|---|---|
| [CommonGrants Grant Seeker MCP](https://github.com/agilesix/cg-mcp-grant-seeker) | Busca convocatorias en APIs compatibles. | Sirve como fuente opcional de descubrimiento. Una coincidencia necesita comprobación geográfica, temporal y económica. |
| [Grant Writer Agent](https://github.com/darylalim/grant-writer-agent) | Investiga encaje con citas y prepara borradores con revisión humana. | Adoptamos el criterio de enlazar afirmaciones con evidencia y marcar datos pendientes. El envío y su comprobante se verifican por separado. |
| [Award Application](https://skills.sh/jezweb/claude-skills/award-application) | Skill de preparación de candidaturas a premios. | Es una referencia para la redacción por pregunta. Los criterios de un premio no acreditan elegibilidad para un programa de créditos. |
| [LangGraph](https://docs.langchain.com/oss/python/langgraph/persistence) y [Google ADK](https://adk.dev/evaluate/) | El primero conserva el punto de ejecución; el segundo documenta cómo evaluar decisiones y uso de herramientas. | Probamos la capacidad de retomar y conciliar un posible envío. Medimos también si el agente descartó una ruta y solicitó el dato correcto. |

La comparación describe capacidades documentadas. No certificamos que un repositorio ajeno haya enviado solicitudes reales ni que sus resultados se reproduzcan en Colombia.

## Prueba emparejada de recomendaciones

Ocho casos ficticios se resolvieron en sesiones independientes de Codex con el mismo modelo, esfuerzo y límite de tiempo. La variante de control recibió los mismos hechos de la empresa y un extracto de los criterios oficiales. La segunda añadió acciones fundadas en soporte oficial y experiencia pública. Reservamos las familias completas FID y PostHog (tres casos) para probar transferencia de una pauta general sin darles recomendaciones específicas de esas familias. El corrector determinista puntúa cada respuesta contra la misma clave, sin recibir la identidad de la variante.

| Indicador | Solo reglas oficiales | Con evidencia adicional |
|---|---:|---:|
| Decisiones correctas de aplicar, preparar o descartar | 8/8 | 8/8 |
| Siguiente comprobación correcta | 8/8 | 8/8 |
| Indicaciones erróneas de aplicar | 0 | 0 |
| Tope correcto en el caso R2 | 1/1 | 1/1 |
| Decisiones correctas en familias reservadas | 3/3 | 3/3 |

**Hubo empate.** El hecho de que una nota comunitaria parezca razonable no basta para promoverla a regla. Esta muestra es pequeña y los escenarios tienen evidencia explícita. Los tiempos registrados corresponden a la decisión del lote. El tiempo hasta un borrador verificable y las aprobaciones reales requieren observación adicional. [Predicciones, tiempos y modelo](evaluation.json) · [Escenarios y corrector](evaluate.py)

## Reproducir

Desde la raíz del repo, estos comandos verifican en local el checksum, el recuento y las puntuaciones, sin tocar la red ni activar el agente.

```sh
python3 research/corpus.py
python3 research/evaluate.py
```

Para recoger fuentes de nuevo, usar `python3 research/corpus.py --refresh` con `requests` y `beautifulsoup4`. Para repetir la lectura de las seis propuestas usar `python3 research/proposal-signals.py` con `pdftotext`; procesa el PDF en memoria y solo conserva qué señales aparecen. Una nueva descarga puede cambiar el orden o el estado de la fuente. Revisar la diferencia antes de sustituir la instantánea.

La evaluación opcional `python3 research/evaluate.py --run` consume dos ejecuciones de un Codex CLI autorizado. Solo utiliza perfiles ficticios en un directorio temporal de lectura. El archivo público guarda decisiones, controles, modelo y tiempos. Los expedientes de las startups permanecen en el entorno privado de cada una.
