# TFD Funding · Agente de postulaciones

Trae el sitio de tu empresa y un gasto que quieras cubrir. El agente investiga qué programas encajan, trabaja contigo en las solicitudes y guarda lo que necesita para retomarlas después.

**[Descargar la última versión](https://github.com/santiSalazarEdu/tfdfunding/releases/latest)** · En la sección Assets, elige **tfdfunding.zip** · [Descargar las diapositivas](https://thefoundersdegree.com/hackathon/guia.pptx) · [Guía del taller](https://thefoundersdegree.com/hackathon/#guia) · [Versiones en GitHub](https://github.com/santiSalazarEdu/tfdfunding/releases)

### Clona el repositorio e instala la skill

En la terminal de tu proyecto, clona el repositorio público por HTTPS.

```sh
git clone https://github.com/santiSalazarEdu/tfdfunding.git
```

En GitHub Desktop, elige **File → Clone Repository → URL** y pega `https://github.com/santiSalazarEdu/tfdfunding.git`.

La carpeta que contiene `SKILL.md`, `scripts/` y `references/` es **`tfdfunding/tfdfunding/`**. Copia esa carpeta interna completa a `.agents/skills/` en tu proyecto para **Codex**, o a `.claude/skills/` para **Claude Code**. El resultado en Codex debe ser `.agents/skills/tfdfunding/SKILL.md`. Abre una sesión nueva en tu proyecto y escribe `$tfdfunding` en Codex o `/tfdfunding` en Claude Code.

Si ya instalaste Node.js, puedes instalar la skill desde el clon con este comando, ejecutado desde la misma carpeta donde clonaste el repositorio.

```sh
npx skills add ./tfdfunding --skill tfdfunding --agent codex --copy -y
```

### Empieza en el hackathon

1. Instala la skill desde el clon con los pasos de arriba. Si usas Claude web y tu cuenta admite skills personalizadas, importa el ZIP de la última versión.
2. Abre una sesión privada de tu empresa. Pega el mensaje de abajo con tu sitio y el gasto que quieres cubrir. Primero investiga el sitio y las fuentes públicas. Después lee la carpeta que elijas y contrasta sus hallazgos con tu contexto previo.
3. Elige si enviarás tú, aprobarás cada solicitud o delegarás un programa o lote por un plazo definido. Para seguir mañana, conserva tu expediente en un espacio privado y persistente. Las cuentas, conectores y horarios dependen del host.

> Usa tfdfunding con mi empresa [sitio oficial]. Queremos cubrir [gasto]. Investiga primero nuestra empresa y aprovecha el contexto que ya compartimos. Encuentra las opciones que encajan y avanza con la mejor. Para empezar quiero revisar cada solicitud antes de enviarla. Dime qué pudiste verificar y qué necesitas de mí.

### Después del taller

Pide «retoma mi expediente, actualiza el catálogo, revisa las respuestas pendientes y busca nuevas convocatorias». La primera importación incorpora todas las vías publicadas en la web. Las siguientes identifican altas, cambios, ausencias y reapariciones. Tu expediente privado conserva tus decisiones y recibos. Puedes usar el agente después del taller y volver sin programar nada. Para acordar seguimiento automático, define frecuencia, número máximo de turnos, vencimiento y permisos. El ejecutor opcional para Codex y Python en macOS/Linux actualiza el catálogo en cada turno autorizado. [Importación, ejecución y pausa](tfdfunding/references/continuidad.md)

El [catálogo web completo](https://thefoundersdegree.com/hackathon/oportunidades.json) incluye convocatorias, canjes del evento, referidos y vías excluyentes. El CSV del paquete conserva la matriz histórica de diciembre de 2026. El agente comprueba vigencia y conveniencia para tu empresa antes de aplicar. Tú eliges qué carpeta, cuentas y conectores usará.

Basada en la matriz y la skill inicial preparadas por Juan Fernando para el AI Funding Hackathon de The Founders Degree.


### Ponlo a trabajar desde tu equipo

En un taller basta abrir la skill en Codex o Claude con el dominio y una carpeta propia. Para trabajo periódico en Linux, macOS o WSL, el motor incluido usa LangGraph y SQLite, una empresa por expediente. Puede aparcar una solicitud si falta un dato y seguir con la siguiente. El programa de turnos funciona en ese equipo o en un servidor privado que siga encendido. Una cuenta de Codex debe estar autenticada allí. La instalación incluye el historial de programas, la búsqueda semanal de convocatorias nuevas, los comprobantes y el mecanismo de pausa. [Instalar, probar y programar el motor](tfdfunding/references/motor.md)

Para recibir avisos de nuevas versiones, abre **Watch → Custom → Releases** en GitHub. Si te ahorró tiempo, puedes dejar una estrella en este repositorio. Si encontraste un programa o un paso que cambió, comparte la fuente pública con el equipo. El ZIP se descarga directamente. [Dejar una estrella](https://github.com/santiSalazarEdu/tfdfunding) · [Proponer una oportunidad o corrección](https://github.com/santiSalazarEdu/tfdfunding/issues/new) · [Ver la investigación pública](research/)
