# API universal v1

Base: `/api/v1/`. Cabecera `Authorization: Bearer $BM_API_KEY`. La clave determina cliente y permisos; se muestra una vez. El panel usa sesión de operador con CSRF. Las claves de integración no acceden a administración.

Contrato OpenAPI en `/openapi.json` con sesión administrativa; guía integrada en `/docs/`. Ejemplos ejecutables en `examples/` para Python, Node.js y curl. Las claves permanecen en el backend del integrador.

| Método | Ruta | Permiso | Función |
|---|---|---|---|
| GET | `status` | Clave válida | Salud de API/base e identidad propia |
| GET | `profiles` | `search` | Perfiles autorizados |
| POST | `products/search` | `search` | Productos locales y generales |
| POST | `images/search` | `search` | Candidatos de imágenes |
| GET | `searches/{id}` | `search` | Resultado propio persistido |
| GET | `candidates/{id}` | `search` | Candidato propio |
| POST | `images/import` | `import` | Importación pendiente de revisión |
| GET | `library` | `library` | Biblioteca propia y compartida autorizada |
| GET | `library/{id}/thumbnail` | `library` | Miniatura protegida |
| GET | `library/{id}/file` | `library` | Imagen normalizada protegida |
| POST | `library/{id}/review` | `approve` | Revisión propia |
| POST | `batches` | `batch`, `search` | Encolar hasta 25 búsquedas |
| GET | `batches/{id}` | `batch` | Estado y referencias a resultados propios |

## Búsqueda

```json
{"name":"Champú de ejemplo","profile":"belleza","brand":"Marca de ejemplo","attributes":{"volume":"1 litro"},"manufacturer_code":"","barcode":"","limit":10}
```

Nombre obligatorio; marca opcional. Los atributos deben existir en el perfil y respetar sus tipos. Perfil autorizado obligatorio. Se rechazan campos arbitrarios, incluido `client_id`.

La respuesta incluye fuentes, degradación, tiempo, caché y candidatos con título, URL, imagen, atributos, puntuación, clasificación, motivos y `verified:false`. `preferred` expresa coincidencia textual, `review` evidencia insuficiente y `excluded` contradicción explícita. La puntuación no es una probabilidad calibrada ni verifica fotografías. Una falla externa permite continuar con índice local y otras fuentes.

## Importación y revisión

```json
{"candidate_id":"IDENTIFICADOR_FICTICIO","rights":"Autorización documentada del titular para este uso"}
```

Requiere catálogo autorizado para el host de imagen y permiso de importación. Los duplicados originales del mismo cliente retornan el activo existente y `meta.duplicate:true`. No se revela información ajena.

```json
{"state":"approved","visual_confirmed":true,"rights_confirmed":true}
```

También admite `pending` y `rejected`. Aprobar exige revisión visual y derechos confirmados. Compartir concede lectura explícita, sin permitir revisión por terceros.

## Lotes

```json
{"kind":"products","searches":[{"name":"Tornillo de ejemplo","profile":"ferreteria","attributes":{"size":"1/2\""}}]}
```

Consultar `batches/{id}`, luego `searches/{search_id}`. El trabajador revalida permiso, suspensión y revocación por búsqueda. Hasta tres lotes pendientes/ejecutándose por cliente. Ante cuota se reintenta posteriormente; los resultados ya guardados se conservan.

## Administración

Sesión de operador y CSRF. Rutas `/admin/` para clientes, credenciales, perfiles, fuentes, comprobaciones, biblioteca compartida, auditoría, resumen y configuración. `POST admin/products` incorpora un producto autorizado al índice. El rastreo está disponible como comando acotado. No existe recuperación de claves completas.

Éxito: `{"data":...,"meta":...}`. Error: `{"error":{"code":"...","message":"..."}}`. 401 autenticación, 403 permiso/CSRF, 404 recurso ajeno o inexistente sin distinguirlos, 409 conflicto/capacidad, 422 parámetros, 429 cuota/concurrencia/intervalo con `Retry-After`, 503 biblioteca no disponible.

Biblioteca: filtros `q`, `state`, `page`, páginas de 24. Auditoría: páginas de 50. Listas administrativas acotadas a 500; para administración masiva deberá ampliarse paginación.


### Vista previa transitoria de candidatos

POST /api/v1/candidates/{candidate_id}/preview (sesión con CSRF o token con permiso search).
Sólo candidatos de búsquedas de imágenes completadas del cliente autenticado, fuente asignada,
habilitada y autorizada. No recibe URL. Consume cuota y concurrencia de búsqueda y respeta
intervalo de fuente, validación DNS/TLS, robots.txt y límites de bytes/píxeles. No permite
redirecciones ni consulta de imagen si robots exige demora. Devuelve data.width, data.height
(dimensiones originales orientadas) y data.thumbnail_base64 (WEBP hasta 384 px, sin metadatos).
No almacena originales ni miniaturas, no crea Asset ni confirma identidad o derechos.
Si falla la descarga, la dimensión sigue desconocida. El panel verifica progresivamente seis
candidatos por tanda, permite ajustar el umbral inicial de 800 px y mostrar iguales/mayores,
menores o todos. El filtro se aplica sólo a dimensiones verificadas en el panel; no es aún
un filtro remoto exhaustivo ni sustituye el contrato de entrega original a un ERP.
