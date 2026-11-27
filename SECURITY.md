# Seguridad

El servicio debe ejecutarse en una red privada, con autenticación y autorización por cliente. No exponer directamente el motor, base de datos, almacenamiento ni panel administrativo.

Las credenciales se generan durante la instalación, se guardan fuera del árbol Git con permisos restrictivos y deben admitir revocación y rotación. Los ejemplos nunca contienen valores operativos reales.

Las URL externas requieren validación de origen, DNS y destino IP, control de redirecciones, límites de descarga y verificación de formato. No confiar en metadatos externos. Cada cliente debe estar aislado de los datos y operaciones de los demás.

## Reporte de vulnerabilidades

Usar el mecanismo privado de reporte de vulnerabilidades de GitHub si está habilitado. Si no está habilitado, acordar un canal privado con el mantenedor antes de enviar detalles. No publicar secretos, exploits operativos ni datos privados en issues públicos.

En caso de exposición accidental de credenciales, revocarlas y rotarlas de inmediato y revisar la exposición del historial y artefactos.

## Estado

Proyecto en desarrollo, sin versión estable ni garantías de seguridad de producción. Las medidas descritas son requisitos, no certificación de implementación.
