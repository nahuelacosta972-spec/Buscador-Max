# Buscador Max

Servicio independiente de búsqueda de productos e imágenes para integrar con cualquier ERP, comercio o aplicación. Una instalación central, perfiles configurables y credenciales independientes por cliente.

## Objetivos

- Núcleo compartido basado en SearXNG, Scrapy y PostgreSQL, sin dependencia obligatoria de IA ni APIs pagas.
- API versionada: nombre, marca opcional y atributos tipados.
- Perfiles extensibles por rubro: universal, ferretería, belleza y otros.
- Panel administrativo privado para clientes, permisos, perfiles, fuentes, biblioteca, auditoría y límites.
- Candidatos de imágenes con procedencia y revisión humana. La coincidencia textual no equivale a verificación visual ni concede derechos de uso.

## Seguridad

Repositorio público: únicamente código genérico, documentación y ejemplos ficticios. Configuración real, credenciales y datos operativos se mantienen fuera del repositorio. Servicio y panel privados por defecto.

## Aplicación ejecutable

Candidata **0.1.0**: Django, API v1 con OpenAPI, panel adaptable, PostgreSQL con búsqueda de texto completo, adaptador SearXNG, extracción Scrapy acotada y biblioteca Pillow. Independiente de cualquier ERP; preserva el prototipo externo.

- Credenciales individuales con visualización única, verificadores seguros, rotación y revocación.
- Aislamiento, permisos, perfiles, fuentes, cuotas y biblioteca por cliente.
- Perfiles universal, ferretería y belleza con reglas editables; equivalencias exactas y revisión de incertidumbre.
- Índice local, búsqueda general y de imágenes, caché, historial, estados degradados y lotes persistentes.
- Importaciones HTTPS protegidas, límites de bytes/píxeles, normalización WebP y miniaturas.
- Derechos de uso y revisión visual obligatorios para aprobar; deduplicación sin revelar datos ajenos.
- Protección por montaje, reserva libre, cuotas y escritor exclusivo de biblioteca.
- Panel: Resumen, Clientes, Perfiles, Fuentes, Buscador de prueba, Biblioteca, Credenciales, Auditoría, Límites y Configuración. Contadores calculados, sin datos de demostración en instalaciones.

## Desarrollo local

Python 3.12 o posterior. SQLite sirve para desarrollo monoproceso; las instalaciones compartidas requieren PostgreSQL.

```sh
python -m venv .venv
.venv/bin/pip install --require-hashes -r requirements.lock
mkdir -p data/library data/static
```

Configurar el entorno según `.env.example` y generar `BM_SECRET_KEY` localmente, sin guardarlo en Git. Para laboratorio exclusivamente local, `BM_SESSION_HTTPS=0` y `BM_REQUIRE_MOUNT=0`. Conservar los valores protectores en una instalación.

```sh
.venv/bin/python manage.py migrate
.venv/bin/python manage.py bootstrap
.venv/bin/python manage.py collectstatic --noinput
.venv/bin/python manage.py runserver localhost:8000 --insecure
```

`bootstrap` pide contraseña por terminal y preserva usuarios y reglas existentes. No crea datos de demostración ni claves de integración.

## Documentación

- [Arquitectura](docs/ARQUITECTURA.md)
- [Instalar, actualizar y recuperar](docs/OPERACION.md)
- [API e integración](docs/API.md)
- [Validación y alcance](docs/VALIDACION.md)
- [Ejemplos Python, JavaScript y curl](examples/)

```sh
.venv/bin/pip install '.[test]'
BM_TESTING=1 .venv/bin/pytest -q
.venv/bin/python tools/check_public.py
```

`tools/validate_isolated.py` reproduce PostgreSQL, HTTP, navegador, reinicio y recuperación en objetivos temporales. Requiere herramientas de prueba; ver el documento de validación.

## Estado

Candidata para evaluación aislada, sin aprobación de producción. No se conectan ERP automáticamente. Los catálogos requieren permisos, robots accesible y validación particular. El extractor inicial admite JSON-LD Product; otros formatos necesitan adaptadores. Las fuentes externas pueden fallar o bloquear consultas.

La puesta en marcha en infraestructura existente y la prueba autenticada remota del prototipo se validan por separado. Las plantillas systemd no se instalan ni habilitan automáticamente. Evidencias públicas exclusivamente sintéticas y depuradas.
