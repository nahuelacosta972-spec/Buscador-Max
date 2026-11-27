# Validación de la candidata 0.1.0

Datos exclusivamente ficticios; bases y procesos temporales. No se ejecutaron cambios en servicios existentes ni se conectaron ERP.

## Comprobaciones ejecutadas

Ejecución final: **82 pruebas aprobadas contra PostgreSQL 16**, sin omisiones. El procedimiento completo también aprobó HTTP, Chromium, reinicio y respaldo/restauración. Datos sintéticos exclusivamente.

Comprobación local SQLite: **79 aprobadas y 3 omitidas**, correspondientes a pruebas exclusivas de PostgreSQL. Las advertencias locales de estáticos corresponden a no haber ejecutado `collectstatic` en ese recorrido; el ensayo completo lo ejecuta y sirve el panel real.

- Suite automatizada en PostgreSQL 16: autenticación válida/inválida, revocación, rotación, scopes, suspensión, sesión administrativa y CSRF.
- Aislamiento de búsquedas, candidatos, biblioteca, revisión y lotes; compartir concede sólo lectura a clientes expresamente autorizados.
- Filtros por marca, código, medidas, fracciones, unidades exactas, exclusiones y equivalencias; incertidumbre a revisión y ninguna imagen aprobada por texto.
- Caché, invalidación al actualizar índice, historial, fallas de fuentes, deduplicación de URL y respuesta degradada con índice local disponible.
- Cuotas por minuto/día y concesiones de concurrencia; conexiones PostgreSQL simultáneas comprobaron que el contador y el límite global no se superan.
- Destinos no públicos, URL inseguras, redirección revalidada, conexión fijada a DNS validado, tamaño de respuesta y robots denegado.
- Imágenes inválidas, SVG disfrazado, píxeles, duplicados, miniaturas, revisión explícita, cuotas, reserva libre y escritor exclusivo.
- Biblioteca ausente/desmontada: rechazo sin crear directorio ni archivos.
- Migraciones, claves foráneas e índice GIN de PostgreSQL.
- HTTP real: autenticación y búsqueda completa mediante motor local sintético que responde por HTTP.
- Chromium real: navegación administrativa, alta de cliente/perfil/fuente, generación/rotación/revocación de claves, aprobación visual sintética, acceso compartido y búsqueda; sin desbordamiento horizontal a anchos 360, 390 y 768, además de escritorio.
- Reinicio controlado de Gunicorn, persistencia de credenciales y salud autenticada posterior.
- Ejecución de herramientas de respaldo/restauración, dump PostgreSQL y biblioteca, recuperación en una base y directorio nuevos, comparación de conteos de todas las tablas y contenido de imagen.

Las capturas en `docs/images/` pertenecen a la aplicación ejecutada con datos de prueba, no a una instalación comercial. El informe definitivo y el número de pruebas se registran en la Bitácora 1 con el commit revisado.

## Reproducción

```sh
.venv/bin/pip install '.[test]'
BM_TESTING=1 .venv/bin/pytest -q
```

Esta ejecución usa SQLite si no se proporciona base; las pruebas específicas de bloqueo PostgreSQL se omiten expresamente allí. No apuntar el entorno de tests a una base instalada.

Para una comprobación completa, disponer de binarios PostgreSQL 16 compatibles, dependencias de prueba y Chromium instalado mediante Playwright o indicar `BM_CHROMIUM_PATH`. El script crea su propio clúster, base, biblioteca y servidor temporales; no usa la configuración de una instalación:

```sh
BM_PG_BIN=/herramientas/postgresql/bin .venv/bin/python tools/validate_isolated.py --screenshots
```

Opcional: `--external` intenta una descarga acotada del sandbox público Books to Scrape. En este entorno se intentó y quedó bloqueada por resolución DNS externa; no se declara aprobada. La validación principal usa un motor HTTP sintético y transporte simulado en las pruebas unitarias de imágenes.

## Pendiente en la instalación

Prueba autenticada remota del prototipo, consulta real al SearXNG existente, fuentes comerciales y calidad visual, permisos y dependencia del montaje, cgroup efectivo, carga junto a otras aplicaciones, acceso desde el extremo privado autorizado y reboot real del host. Tampoco se certifica un corte sin interrupción ni seguridad de producción por ejecutar una suite.

El transporte seguro no elude restricciones de red, robots, bloqueos ni términos. El extractor inicial tiene alcance acotado a JSON-LD Product. Las plantillas systemd están preparadas para adaptar y revisar, sin instalación ni habilitación automática.
