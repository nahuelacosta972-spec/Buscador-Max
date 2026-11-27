# Reglas de trabajo

## Alcance y privacidad
- Repositorio público. Publicar exclusivamente código genérico, documentación depurada y datos ficticios.
- Nunca incluir secretos, claves, tokens, contraseñas, IP o dominios reales de instalaciones, nombres de hosts, rutas privadas de infraestructura, datos personales, identificadores de clientes, logs reales, imágenes privadas ni volcados de bases de datos. Aplicar también a issues, PR, commits, capturas y artefactos.
- Mantener secretos y configuración de cada instalación fuera del repositorio. Usar valores ficticios en ejemplos. Revisar contenido y diff antes de publicar. Si se filtra un secreto, revocarlo inmediatamente; eliminarlo del último commit no basta.
- No conectar ejecutores privados a código no confiable del repositorio público.

## Desarrollo
- Auditar antes de modificar. No crear ramas sin autorización. No desplegar automáticamente ni tocar servicios externos sin autorización.
- Motor independiente de cualquier ERP. Perfiles de rubro configurables, identidad del cliente derivada de la credencial, aislamiento de datos, permisos y límites por cliente.
- Sin dependencia obligatoria de IA ni APIs pagas. Respetar condiciones de fuentes, robots y límites de acceso; no eludir bloqueos.
- Ninguna imagen aprobada por coincidencia textual solamente. Conservar procedencia, verificar derechos, formato, tamaño y dimensiones.
- Validar entradas y salidas; prevenir SSRF, aplicar límites de recursos, no registrar secretos. Red privada por defecto.
- Pruebas con datos sintéticos, documentar resultados reales y pendientes. Mantener cambios reversibles y registrar avances en bitácora pública depurada. Evidencia operativa sensible solo en registros privados.
- No declarar aprobada una prueba no ejecutada. Validar antes de integrar o desplegar.
