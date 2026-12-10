# Un agente por empresa

Al abrir la skill, el founder puede trabajar en el chat. Para que siga después de cerrar la sesión, instala el motor en un equipo que controles. Durante el taller usa tu equipo y una carpeta con los documentos que elegiste. Para turnos cuando el portátil esté apagado, usa un servidor privado con disco persistente, credenciales propias de la misma empresa y un programador. Conserva una sola copia activa del expediente para impedir envíos duplicados.

## Instalar y hacer el primer turno

Requiere macOS, Linux o WSL, Python 3.11 o superior y una sesión de Codex CLI. Comprueba `codex --version` y `codex login status` en el entorno donde correrá. Si hay que iniciar sesión, usa `codex login` allí. Primero clona el repositorio o descarga y descomprime el ZIP. Si clonaste el repositorio, usa la ruta absoluta de la carpeta interna `tfdfunding/tfdfunding`. Debe contener `SKILL.md` y `requirements.txt`. En los ejemplos cambia las rutas y el vencimiento por los que acordaste con el founder.

```sh
skill="/ruta/absoluta/tfdfunding"
expediente="$HOME/TFD/mi-startup"
umask 077
mkdir -p "$expediente"
cd "$expediente"
python3.11 -m venv .venv
.venv/bin/python -m pip install -r "$skill/requirements.txt"
```

Acuerda las acciones en `mandato.md` dentro de ese expediente. Si solo vas a probarlo, puedes escribir «Investigar con fuentes públicas y preparar borradores privados. Yo realizaré los envíos». Crea un directorio aparte con los materiales que sí autorizas para el proveedor de IA que usas. Incluye notas MD/TXT/CSV, documentos DOCX, diapositivas PPTX y PDF con texto. La lectura de PDF usa pdftotext de Poppler si está disponible en el equipo. Lee hasta 40 páginas de un PDF o 60 diapositivas por archivo dentro del límite de texto. Las imágenes, tablas como imagen, documentos escaneados, archivos cifrados o demasiado grandes y lecturas parciales quedan para revisar. Puedes exportar el extracto pertinente a texto en la misma carpeta. Si omites `--carpeta`, seguirá con el sitio y las correcciones que pongas en `correcciones.md`.

```sh
.venv/bin/python "$skill/scripts/flujo.py" iniciar --empresa https://tu-empresa.example --carpeta /ruta/fuentes-elegidas
.venv/bin/python "$skill/scripts/ciclo.py" --una-vez --plan taller --cada-horas 6 --ciclos 12 --casos-por-turno 2 --hasta 2027-01-10T18:00:00-05:00
.venv/bin/python "$skill/scripts/flujo.py" estado
```

El primer nodo consulta el dominio. El segundo contrasta hechos con la carpeta elegida. Luego sincroniza el catálogo completo, descubre vías nuevas y ordena la cola según el gasto y la elegibilidad reales. Para cada caso revisa bases, formulario y experiencias de founders, prepara una decisión y guarda evidencia. La búsqueda recibe datos públicos. La comparación de documentos usa tu sesión de Codex con búsqueda y conectores desactivados. Los documentos autorizados que se incluyan en la comparación se procesan con tu proveedor de IA. La ficha privada `perfil.json` y los casos en `casos/` te permiten inspeccionar el trabajo. Puedes corregir los hechos en `correcciones.md`.

## Programar, reanudar y detener

El comando anterior ejecuta un turno ya vencido. Para continuar, usa el mismo comando, directorio, fecha y plan con cron, systemd o el programador de tu equipo. También puedes omitir `--una-vez` y mantener el proceso bajo un supervisor. Ejemplo de crontab para un equipo Linux o macOS que permanecerá encendido (usa **rutas absolutas** y el PATH que contiene tu Codex CLI):

```cron
17 * * * * cd "/ruta/mi-startup" && "/ruta/mi-startup/.venv/bin/python" "/ruta/tfdfunding/scripts/ciclo.py" --una-vez --plan taller --cada-horas 6 --ciclos 12 --casos-por-turno 2 --hasta 2027-01-10T18:00:00-05:00 >> "/ruta/mi-startup/turnos.log" 2>&1
```

Dos disparos simultáneos compiten por un candado. El agente trabaja en los casos de uno en uno y devuelve a la cola los que esperan acceso o contestación, con fecha de revisión. Para adelantar un caso, agrega la evidencia a las correcciones y ejecuta `flujo.py retomar EMPRESA/PROVEEDOR/EDICION`. Revisa el próximo disparo en el programador y comprueba el resultado de un turno iniciado por él en `turnos.log`. Con el archivo `PAUSA` en el expediente se impiden nuevos pasos de red y envíos. Detén también el supervisor para interrumpir una operación en curso. Hay instrucciones para cerrar o renovar un plan en [continuidad](continuidad.md).

## Enviar con una conexión propia

El founder puede hacer personalmente el envío con el paquete preparado. Para delegarlo, configura el [permiso y la versión final](continuidad.md) e identifica una integración admitida por el proveedor. El motor admite dos conexiones por caso: una de envío y otra de consulta del historial. Pueden ser perfiles locales de Codex limitados al MCP de esa empresa, o ejecutables locales de una integración ya autorizada. Usa un entorno sin credenciales ni conectores de otras empresas. En cada perfil comprueba la lista efectiva de herramientas: el de consulta solo debe leer y el de envío solo debe tener las acciones aprobadas para ese proveedor. Mantén permisos y configuración bajo control del titular.

Crea fuera del expediente un archivo protegido como el siguiente y añade `--adaptadores /ruta/conexiones.json` a `flujo.py iniciar`. Usa la clave estable que aparece en `flujo.py estado`. Las URLs de la vía de referido y la vía directa para un mismo programa y edición comparten expediente. El mapa es local a tu empresa.

```json
{
  "empresa/proveedor/edicion": {
    "cuenta": "cuenta-corporativa",
    "destinos": ["https://programa.example/apply"],
    "hasta": "2027-01-10T18:00:00-05:00",
    "submit": {"perfil_codex": "proveedor-envio"},
    "verify": {"perfil_codex": "proveedor-consulta"}
  }
}
```

Un ejecutable local se configura con la ruta absoluta en lugar del objeto de perfil. Recibe un único paquete JSON por la entrada estándar. En la salida devuelve `{"key":"empresa/proveedor/edicion","status":"unknown","reference":"","reason":""}` o un estado confirmado `submitted`, `approved` o `rejected` con folio o referencia de la cuenta y ronda. Cuando hay anexos, cada uno incluye archivo y SHA-256 dentro de la carpeta autorizada. El motor comprueba la huella de los archivos antes del envío. Identifica tarjetas, pagos, firmas, certificaciones y consentimientos en el campo `acciones_especiales`; el mandato debe autorizar las acciones correspondientes. El adaptador de envío transmite como máximo una vez. El de consulta debe leer sin escribir. Un clic previo queda bloqueado por el registro aun si el proceso muere antes de guardar el siguiente checkpoint. Solo la consulta independiente concilia el envío. Ante una negativa sin explicación conserva el motivo «desconocido». Si el portal requiere identidad personal, una firma, MFA o un conector que aún no tienes, el siguiente paso queda a nombre del titular.

[Persistencia de LangGraph](https://docs.langchain.com/oss/python/langgraph/persistence) · [Ejecución duradera y efectos externos](https://docs.langchain.com/oss/python/langgraph/durable-execution)
