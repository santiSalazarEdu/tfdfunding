# TFD Funding · Agente de postulaciones

Trae el sitio de tu empresa y un gasto que quieras cubrir. El agente investiga qué programas encajan, trabaja contigo en las solicitudes y guarda lo que necesita para retomarlas después.

**[Descargar la skill](https://thefoundersdegree.com/hackathon/tfdfunding.zip)** · [Descargar las diapositivas](https://thefoundersdegree.com/hackathon/guia.pptx) · [Guía del taller](https://thefoundersdegree.com/hackathon/#guia) · [Versiones en GitHub](https://github.com/santiSalazarEdu/tfdfunding/releases)

### Empieza en el hackathon

1. En Claude, si tu cuenta permite subir skills, importa el ZIP como skill personalizada y habilítala. En Codex u otro host compatible con Agent Skills, puedes instalarla con `npx skills add santiSalazarEdu/tfdfunding --skill tfdfunding`. También puedes abrir la carpeta `tfdfunding/` en un host compatible.
2. Abre una sesión privada de tu empresa. Pega el mensaje de abajo con tu sitio y el gasto que quieres cubrir. El agente puede empezar por información pública y pedir después un dato, acceso o documento concreto.
3. Elige si enviarás tú, aprobarás cada solicitud o delegarás un programa o lote por un plazo definido. Para seguir mañana, conserva tu expediente en un espacio privado y persistente. Las cuentas, conectores y horarios dependen del host.

> Usa tfdfunding con mi empresa [sitio oficial]. Queremos cubrir [gasto]. Investiga primero nuestra empresa y aprovecha el contexto que ya compartimos. Encuentra las opciones que encajan y avanza con la mejor. Para empezar quiero revisar cada solicitud antes de enviarla. Dime qué pudiste verificar y qué necesitas de mí.

### Después del taller

Pide «retoma mi expediente, actualiza el catálogo, revisa las respuestas pendientes y busca nuevas convocatorias». La primera importación incorpora todas las vías publicadas en la web. Las siguientes identifican altas, cambios, ausencias y reapariciones. Tu expediente privado conserva tus decisiones y recibos. Puedes usar el agente después del taller y volver sin programar nada. Para acordar seguimiento automático, define frecuencia, número máximo de turnos, vencimiento y permisos. El ejecutor opcional para Codex y Python en macOS/Linux actualiza el catálogo en cada turno autorizado. [Importación, ejecución y pausa](tfdfunding/references/continuidad.md)

El [catálogo web completo](https://thefoundersdegree.com/hackathon/oportunidades.json) incluye convocatorias, canjes del evento, referidos y vías excluyentes. El CSV del paquete conserva la matriz histórica de diciembre de 2026. El agente comprueba vigencia y conveniencia para tu empresa antes de aplicar. La instalación no concede acceso a tu correo, navegador ni documentos.

Basada en la matriz y la skill inicial preparadas por Juan Fernando para el AI Funding Hackathon de The Founders Degree.
