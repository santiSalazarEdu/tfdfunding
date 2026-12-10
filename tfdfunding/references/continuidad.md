# Ejecutar y retomar

Trabaja en un directorio privado y persistente por entidad, fuera del repositorio y de la carpeta de la skill. Usa almacenamiento con acceso restringido y permisos de archivos privados. Guarda un perfil con hechos y sus fuentes, un expediente por convocatoria y un índice de casos. Cada expediente identifica entidad legal, proveedor, programa, vía compatible, ronda, alias, dominio oficial, estado, evidencia, datos compartibles, permisos vigentes, último cambio, plazo y zona, responsable, siguiente acción y próxima revisión. Guarda referencias a documentos privados en lugar de copiar su contenido. Permite que el founder consulte, corrija, revoque o elimine su expediente y detenga el seguimiento.

## Incorporar el catálogo y revisar las novedades

Desde el directorio de esa empresa, deja constancia del alcance en `mandato.md`, aunque sea solo investigación privada. Usa Python 3 y sustituye `/ruta/tfdfunding` por la carpeta instalada.

```sh
python3 /ruta/tfdfunding/scripts/catalogo.py actualizar
python3 /ruta/tfdfunding/scripts/catalogo.py ver --cambios
python3 /ruta/tfdfunding/scripts/catalogo.py ver
```

El primer comando descarga el JSON público completo y devuelve la cantidad de vías presentes y los cambios por identificador. Para importar una descarga del mismo catálogo usa `actualizar --archivo /ruta/oportunidades.json`. Un archivo local acredita el contenido de esa copia en la fecha de importación. Para consultar sin conexión usa `ver` o `ver --id ID`, que devuelve el historial de esa vía. Si la descarga falla o resulta inválida, conserva la última consulta válida, informa su fecha y fuente y verifica las condiciones actuales antes de actuar. En un host sin Python, recupera el mismo JSON completo o una copia aportada por el founder y conserva por ID las versiones y sus fechas en su almacén privado. Si el host carece de persistencia, devuelve el expediente para retomarlo en la próxima sesión.

El índice `catalogo-web.sqlite3` contiene las observaciones públicas. Guarda por separado la decisión del founder, sus notas, fechas de revisión, envíos y folios en el expediente de la empresa. Asocia los ID web con la clave canónica de empresa/proveedor/ronda de ese expediente. Varias vías pueden llevar al mismo caso. Al incorporar un ID nuevo, reconcilia los alias, las solicitudes y los canjes anteriores. Una modificación conserva la versión anterior para revisar qué condición cambió y si afecta la decisión. Una vía ausente o reaparecida requiere verificar la fuente oficial. Un cierre confirmado suspende las nuevas solicitudes de esa ronda y conserva sus recibos, respuestas y tareas pendientes. Para beneficios de evento comprueba público, corte y vencimiento del canje. Para referidos comprueba la afiliación y la invitación. Nunca abras una nueva solicitud a partir de un cambio de catálogo por sí solo.

## Ciclos con el alcance acordado

Para una instalación nueva, sigue [Motor de la skill](motor.md). `flujo.py iniciar` vincula la empresa y activa LangGraph para el mismo `ciclo.py`. Los expedientes de la versión 1.1 siguen disponibles con sus mandatos, presupuestos y recibos.

1. Al reiniciar, lee permisos, correcciones, cola e historial. Reconcilia primero cualquier envío incierto. Reabre solicitudes con novedades o revisión vencida. Comprueba también nuevas convocatorias dentro del alcance. Si el plazo ya pasó, comprueba la siguiente ronda en vez de repetir la vencida.
2. Conserva una sola clave estable por empresa/proveedor/convocatoria, compartida por vías que se excluyen. Antes de cualquier envío, llama a `python3 RUTA/scripts/envio.py reservar CLAVE --paquete paquete.json` dentro del directorio privado común de esa empresa. Para un clic anterior, incluso manual, con resultado desconocido, usa primero `heredar CLAVE REFERENCIA` y reconcilia. Incorpora recibos antiguos con heredar y confirmar. Solo una reserva nueva exitosa permite el primer clic. Un fallo, caída o timeout tras reservar deja la clave bloqueada. Comprueba el portal, la cuenta y el correo limitado al proveedor. Tras confirmación usa `... confirmar CLAVE REFERENCIA` (folio o referencia privada sin secretos). Tras prueba concluyente de ausencia y reconfirmar permiso usa `... liberar CLAVE REFERENCIA`; nunca liberes por silencio o por el paso del tiempo. Si el entorno no ejecuta scripts, usa una operación atómica equivalente del host. Sin exclusión duradera, entrega el paquete para envío manual. Usa el mismo expediente para todas las sesiones y dispositivos.
3. Pon fecha a los casos pendientes según plazo o SLA del programa y acuerda frecuencia, vigencia, presupuesto máximo de ciclos y ventana de contacto con el founder. Para sesiones puntuales el founder puede volver con «retoma mi expediente». Para ejecución continua usa un disparador recurrente que abra el mismo expediente con la skill y herramientas autorizadas. Comprueba el ID y la próxima ejecución. Si no hay integraciones activas, deja el bloqueo preciso y la alternativa.
4. Para un host POSIX con Python 3 y Codex CLI autenticado, ejecuta el script de la instalación desde el directorio privado de la empresa. El ejecutor dirige al agente al archivo `SKILL.md` de esa misma instalación. Conserva este directorio de trabajo para todos los planes de esa empresa.

Ejemplo de un período previamente autorizado, con revisión cada 24 horas, siete turnos en total y vencimiento con zona:

```sh
python3 /ruta/tfdfunding/scripts/ciclo.py --plan enero-2027 --cada-horas 24 --ciclos 7 --hasta 2027-01-12T17:00:00-05:00
```

Mantén el proceso bajo un supervisor si debe sobrevivir al cierre de la terminal. También puedes invocar el mismo comando con `--una-vez` desde el programador acordado. Usa siempre el mismo ID y directorio en los reintentos. El ejecutor conserva el presupuesto, el intervalo y el vencimiento originales, con opción de restringirlos. Para interrumpir una ejecución crea `PAUSA` y detén el supervisor. Si revocas el permiso, actualiza o retira el mandato y reconcilia cualquier acción ya iniciada.

Para cerrar un período ejecuta `python3 /ruta/tfdfunding/scripts/ciclo.py --plan enero-2027 --cerrar-plan` una vez detenido su proceso. El cierre es definitivo para ese ID. Para renovar, registra la nueva autorización con sus límites y fechas, retira `PAUSA` únicamente si se autoriza reanudar y ejecuta el comando con un **nuevo ID**. Un período debe quedar cerrado antes de iniciar el siguiente. Se conservan las decisiones, todos los turnos y los recibos. Los expedientes de versiones anteriores y los comandos que omiten `--plan` usan el ID `inicial`. Un ZIP importado por sí solo no programa turnos. En hosts sin este ejecutor, usa una tarea recurrente autorizada y un almacén persistente con escrituras atómicas.

## Modelo de mandato privado

Entidad y dominio verificados; persona que autoriza y facultad; modo (manual, por versión, delegado); proveedores, rondas, cuenta, destino y acciones; lista de hechos/anexos que admite divulgar; pagos, firmas y condiciones permitidos; importes, número de envíos y ciclos máximos; comienzo, vencimiento con zona y cómo revocar. Ante silencio, empieza con investigación y borradores privados. Antes de transmitir, comprueba el mandato vigente, PAUSA, identidad de cuenta, condiciones del proveedor y saldo de los límites. Si dos sesiones comparten un mandato, serializa todo el tramo de verificación y escritura, incluida la actualización de los límites del lote.

### Permiso y paquete que lee el registro

Para usar el registro local, el founder entrega su autorización por un canal verificable. Conserva la referencia en privado. Traduce fielmente el alcance a `permiso.json` y muéstraselo al titular; nunca crees, renueves ni amplíes permisos por iniciativa propia. Un conector o almacén con permisos separados puede custodiar este archivo en un host compartido. En el modo manual el agente no reserva ni pulsa enviar. Para un paquete individual calcula el SHA-256 del archivo final, inclúyelo en la aprobación y en `versiones`. En un lote enumera las claves concretas y los destinos oficiales. El identificador del permiso permanece estable durante todo el lote y sus reintentos. Usa el mismo identificador canónico de ronda aunque existan alias. Un nuevo mandato requiere nueva evidencia; verifica intentos previos, incluidos los heredados, y vincula cada intento aplicable con `heredar CLAVE REFERENCIA --permiso-previo ID` para descontarlo del cupo. Si el vínculo es dudoso, pausa el lote hasta reconciliar el saldo. Cada clave admite solo sus propios destinos, bajo la cuenta indicada.

Ejemplo ficticio de `permiso.json`:

```json
{"id":"lote-ficticio","evidencia":"ref-privada-de-autorizacion","modo":"individual","desde":"2027-01-01T09:00:00-05:00","hasta":"2027-01-03T17:00:00-05:00","cuenta":"cuenta-empresa","rutas":{"empresa/proveedor/ronda-1":["https://programa.example/apply"]},"max_envios":1,"versiones":{"empresa/proveedor/ronda-1":"SHA256_DEL_PAQUETE_APROBADO"}}
```

En `paquete.json` incluye `clave`, `cuenta`, `destino`, los valores exactos de los campos, condiciones y referencias con huellas de los anexos autorizados. Mantén la versión reservada inmutable y verifica que el portal y los archivos coinciden con ella antes del clic. El registro verifica alcance, vigencia, cupo y, en modo individual, versión. La identidad del autorizante, el permiso de divulgación de cada dato y los términos deben comprobarse en el canal y el portal. Con delegación usa `"modo":"delegado"` y el alcance específico acordado. Para ejecución desatendida, usa herramientas con credenciales acotadas a esa entidad y un almacén que impida al agente modificar su propio mandato. En su ausencia, opera con revisión humana antes de transmitir.
