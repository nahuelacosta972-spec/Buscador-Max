# Arquitectura propuesta

Estado: candidata ejecutable 0.1.0; pendiente de validación en la instalación existente.

## Componentes
- API universal versionada: recibe nombre, marca opcional, atributos tipados y perfil autorizado; devuelve candidatos, procedencia y motivo de clasificación.
- Motor compartido: adaptador SearXNG, extracción Scrapy de fuentes permitidas, índice PostgreSQL.
- Perfiles: universal, ferretería, belleza y extensiones configurables. No incluir IDs ni dependencias de un ERP concreto.
- Biblioteca: validación y huellas de archivos, permisos por cliente; deduplicación física sin exponer metadatos ajenos.
- Panel privado: clientes, credenciales (rotación/revocación), perfiles, fuentes, biblioteca, auditoría y límites.
- Integraciones: adaptadores del lado de cada ERP. La aprobación y publicación final requieren autorización.

## Seguridad y disponibilidad
Identidad derivada de credenciales; no confiar en identificadores de cliente enviados por el solicitante. Separar permisos de búsqueda, importación y administración. Limitar concurrencia, consultas y almacenamiento. Configuración real externa al repo. Acceso privado por defecto, sin dominio público obligatorio. Si falla una fuente, informar degradación sin eludir bloqueos.

## Validación
Pruebas unitarias con ejemplos ficticios, integración con fuentes de demostración, pruebas negativas de autenticación y aislamiento, límites y recuperación. No modificar un ERP operativo durante desarrollo del núcleo.

## Implementación

Django gestiona modelos, migraciones, sesiones, CSRF y contraseñas. Django Ninja expone la API v1 y genera OpenAPI. El panel usa HTML/CSS/JavaScript local sin servicios externos ni bibliotecas comerciales.

PostgreSQL dedicado almacena clientes, credenciales, perfiles, fuentes, productos, búsquedas, candidatos, imágenes, auditoría y lotes. GIN sobre texto normalizado acelera búsqueda local. SQLite queda para laboratorio monoproceso. `preflight` rechaza tablas ajenas para impedir migrar sobre el prototipo.

La identidad proviene exclusivamente de una clave con 288 bits aleatorios. Sólo se conserva SHA-256; la clave completa se entrega una vez. Permisos de credencial y cliente se intersectan. Las rutas administrativas exigen sesión de operador, nunca una clave de integración.

Las cuotas usan bloqueo de fila PostgreSQL. Un registro compartido serializa la asignación de concesiones de concurrencia entre trabajadores. Las concesiones expiran tras un corte abrupto. Cada fuente tiene intervalo mínimo y estado de salud; sus errores privados no se propagan.

Los candidatos se clasifican por nombre, marca, códigos y atributos tipados: preferente, revisión o excluido. No hay probabilidades calibradas ni verificación visual automática. Las medidas se comparan exactamente, incluidas fracciones de pulgada. Las reglas y equivalencias son editables sin modificar el motor.

La caché es por cliente, consulta, reglas, fuentes y versión del índice. Cada petición conserva su propio historial. Los lotes se guardan en base, procesan una cantidad finita y revalidan credenciales y permisos por búsqueda. Un corte entre terminar una búsqueda y guardar su referencia puede repetirla al reanudar; no hay promesa de ejecución exactamente una vez.

El rastreador es un comando explícito de una página JSON-LD Product, sin seguir enlaces. Usa Scrapy con transporte HTTPS seguro, robots obligatorio, límites, TLS verificado, sin redirecciones ni consolas remotas. Otros formatos requieren adaptadores propios autorizados.

Las importaciones verifican fuente/host autorizado, robots, IP pública y TLS con DNS fijado. No usan proxies ambientales ni siguen redirecciones. Pillow verifica contenido real, píxeles y dimensiones; convierte eliminando metadatos y produce WebP y miniatura. La huella original deduplica dentro de cada cliente. Compartir concede lectura, no revisión a terceros.

La biblioteca usa `flock` entre procesos, límite global, cuota por cliente y reserva libre. Se comprueba montaje; el directorio subyacente desmontado debe ser inaccesible a la cuenta del servicio. Es un límite de aplicación, no una cuota de filesystem ni control sobre escrituras administrativas externas.

La plantilla inicial contempla un trabajador Gunicorn con dos hilos y un trabajador de lotes finito opcional. Los límites efectivos y la convivencia con otras aplicaciones deben validarse en cada host. No se reinstalan motores ni se modifican servicios o redes ajenos.

El panel carga miniaturas únicamente desde la biblioteca protegida. Escapa textos externos, protege enlaces y aplica CSP. La configuración real y los respaldos nunca pertenecen al repositorio.
