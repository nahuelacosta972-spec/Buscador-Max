# Seguridad

El servicio debe ejecutarse en una red privada, con autenticación y autorización por cliente. No exponer directamente el motor, base de datos, almacenamiento ni panel administrativo.

Las credenciales se generan durante la instalación, se guardan fuera del árbol Git con permisos restrictivos y deben admitir revocación y rotación. Los ejemplos nunca contienen valores operativos reales.

Las URL externas requieren validación de origen, DNS y destino IP, control de redirecciones, límites de descarga y verificación de formato. No confiar en metadatos externos. Cada cliente debe estar aislado de los datos y operaciones de los demás.

## Reporte de vulnerabilidades

Usar el mecanismo privado de reporte de vulnerabilidades de GitHub si está habilitado. Si no está habilitado, acordar un canal privado con el mantenedor antes de enviar detalles. No publicar secretos, exploits operativos ni datos privados en issues públicos.

En caso de exposición accidental de credenciales, revocarlas y rotarlas de inmediato y revisar la exposición del historial y artefactos.

## Estado

Proyecto en desarrollo, candidata 0.1.0, sin versión estable ni certificación de seguridad de producción. Las pruebas ejecutadas y sus límites se documentan en `docs/VALIDACION.md`.

La implementación incluye permisos por cliente, sesiones con CSRF, claves aleatorias con verificadores no recuperables, cuotas y concurrencia PostgreSQL, biblioteca aislada, descarga HTTPS con DNS fijado, límites y revisión humana. La excepción de fuente interna es exclusiva del administrador para SearXNG; no se utiliza para URLs de imágenes o catálogos.

La instalación requiere acceso privado, HTTPS o transporte protegido, cuenta sin privilegios, almacenamiento montado con barrera de permisos subyacentes y base dedicada. El clúster de prueba no es una configuración de producción. No conectar runners privados a pull requests públicos ni ejecutar instrucciones de fuentes externas como código.
