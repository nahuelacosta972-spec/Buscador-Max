# Instalar, actualizar, respaldar y recuperar

Los ejemplos son ficticios. La configuración de cada instalación permanece fuera del repositorio. Se prepara una candidata independiente, preservando el prototipo.

## Preparación

Auditar capacidad, cuenta sin privilegios, montaje, PostgreSQL y acceso privado. No abrir puertos, cambiar DNS, modificar túneles ni reiniciar servicios ajenos. La biblioteca necesita montaje exclusivo o bind autorizado; el directorio subyacente desmontado debe impedir escritura a la cuenta del servicio.

Crear una base NUEVA y un rol dedicado sin superusuario, CREATEDB ni CREATEROLE. No relajar autenticación existente. No usar bases del prototipo ni de otros sistemas. El esquema Django no convierte tablas anteriores.

Copiar `.env.example` a un archivo privado FUERA del checkout, modo `0600`. Reemplazar todos los valores ficticios. Generar el secreto en terminal privada con `python -c 'import secrets; print(secrets.token_urlsafe(48))'`, sin pegarlo en chats o issues. Formato literal `BM_NOMBRE=valor`, sin sustituciones shell ni comillas envolventes. Codificar caracteres reservados en URL PostgreSQL; `BM_DATABASE_HOST` permite socket local.

Desde un checkout del commit revisado:

```sh
python tools/prepare_release.py --env-file /config/privada/service.env --target /releases/candidata-ejemplo
```

Prepara dependencias con hashes, valida permisos y configuración y muestra plan de migración. No aplica migraciones, reemplaza carpetas existentes, instala unidades ni arranca servicios. Ante interrupción conserva la carpeta parcial: inspeccionar y usar otro destino; no se borra automáticamente.

## Inicialización aislada

`configured.py` carga configuración protegida sin ejecutar su contenido:

```sh
.venv/bin/python tools/configured.py --env-file /config/privada/service.env check
.venv/bin/python tools/configured.py --env-file /config/privada/service.env preflight
.venv/bin/python tools/configured.py --env-file /config/privada/service.env migrate --plan
.venv/bin/python tools/configured.py --env-file /config/privada/service.env migrate --noinput
.venv/bin/python tools/configured.py --env-file /config/privada/service.env bootstrap
.venv/bin/python tools/configured.py --env-file /config/privada/service.env collectstatic --noinput
```

`preflight` es repetible y de solo lectura: exige PostgreSQL, montaje, permisos y secreto adecuado, y rechaza tablas ajenas. `--allow-sqlite` permite laboratorio con guardas reducidas explícitamente. Aplicar migraciones sólo después de verificar la base nueva.

`bootstrap` preserva usuarios, contraseñas y reglas existentes. Solicita contraseña robusta por terminal. Para cambiarla usar `changepassword`, nunca argumentos con una contraseña.

Adaptar las plantillas `deploy/` en una COPIA PRIVADA: rutas, cuenta, permisos de socket, `RequiresMountsFor` y `BindsTo` del montaje real. Los nombres son exclusivos de candidata. No reemplazar unidades existentes. La web y el trabajador tienen límites separados de CPU/RAM; comprobar cgroup efectivo. Revisar el plan y autorizar los cambios de infraestructura antes de instalar/habilitar unidades.

Acceder mediante red privada, SSH autorizado o gateway HTTPS privado existente. Cookies HTTPS por defecto. `BM_SESSION_HTTPS=0` sólo para laboratorio local o acceso protegido por SSH, nunca publicación directa. No confiar indiscriminadamente en cabeceras de proxy. No se necesita dominio contratado.

## Fuentes, clientes y verificación

Probar estado autenticado y rechazo de clave incorrecta desde el extremo autorizado. Crear dos clientes ficticios y comprobar aislamiento, suspensión, rotación, búsquedas, degradación, importación y revisión.

Agregar SearXNG existente como motor interno sólo después de verificar su URL privada. Registrar permiso/condiciones, habilitarlo y asignarlo al cliente. El buscador del panel tiene su propio espacio; elegir fuentes en Configuración. Las fotos requieren fuente de catálogo separada autorizada para el host de imagen.

Indexar una página JSON-LD Product con la cuenta limitada:

```sh
.venv/bin/python tools/configured.py --env-file /config/privada/service.env crawl_catalog --client CLIENTE_FICTICIO --source 1 --url https://catalog.example.invalid/item
```

No sigue enlaces ni descarga fotografías. Bloquea ante robots indisponible/denegado. Otros formatos requieren adaptador y pruebas. No existe rastreo periódico automático.

Procesar lotes con `runjobs --max-jobs 1` o el timer dedicado, después de autorizar su instalación. Supervisar errores, cuotas y consumo junto a las aplicaciones existentes.

## Respaldo

```sh
.venv/bin/python tools/backup.py --env-file /config/privada/service.env --output /backups/ejemplo-nuevo
```

Requiere `pg_dump` compatible en PATH. Verificar espacio para dump y biblioteca. Genera directorio privado NUEVO, dump custom, biblioteca y manifiesto SHA-256. Bloquea importaciones durante la captura; PostgreSQL proporciona snapshot consistente y no hay eliminación de imágenes desde la aplicación. Las búsquedas pueden continuar.

Guardar configuración privada y versión de código en respaldo protegido separado. No subir respaldos a Git. Ante falla conserva salida parcial; no equivale a respaldo válido. Retención y copia externa dependen de cada instalación; no se borran respaldos automáticamente.

## Recuperación en destinos nuevos

Crear base VACÍA y biblioteca VACÍA con montaje independiente, y configuración que apunte exclusivamente a esos destinos:

```sh
.venv/bin/python tools/restore_empty.py --env-file /config/privada/recuperacion.env --backup /backups/ejemplo-nuevo
```

Verifica hashes, rutas, límite global y reserva libre. Rechaza tablas/archivos existentes; restaura PostgreSQL en una transacción. No borra objetivos existentes. Si falla, conserva archivos parciales. Validar conteos, imágenes, permisos, claves y acceso antes de activar.

## Actualización y retorno

1. Fijar commit, revisar diff/seguridad y ejecutar pruebas aisladas.
2. Preparar release nueva sin modificar la vigente. Leer `migrate --plan` y evaluar compatibilidad.
3. Respaldar y ensayar recuperación en destinos nuevos; conservar código anterior.
4. Autorizar reinicio/cambio del servicio propio; drenar importaciones y lotes, sin detener aplicaciones ajenas.
5. Aplicar migraciones compatibles, cambiar puntero de release y comprobar salud autenticada, sesión, búsqueda y biblioteca.
6. Volver al código anterior sólo si el esquema es compatible. No restaurar una base vieja sobre nuevas escrituras: conservarlas y resolver en una copia nueva.

No hay autopromoción, modificación de otros repositorios, reboot ni integración automática de ERP. El reinicio real del host, los permisos del montaje y la capacidad bajo carga deben comprobarse en la instalación.
