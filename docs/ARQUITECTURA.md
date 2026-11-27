# Arquitectura propuesta

Estado: diseño, pendiente de implementación y validación.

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
