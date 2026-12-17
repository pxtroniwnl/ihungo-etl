# Contratos de datos

Cada fuente que entra al ETL tiene un contrato: un JSON Schema con un bloque `x-contrato` que dice quién es el dueño, con qué frecuencia llega, cuál es la llave natural, a qué tabla va y qué fuente manda si dos traen el mismo registro.

## Reglas
- Un archivo por contrato y versión: `<nombre>.v<mayor>.json`.
- Versión semántica: un campo nuevo opcional sube la versión menor (1.1.0); quitar o cambiar un campo sube la mayor (2.0.0) y se avisa al dueño del dato antes de activarla.
- Ningún contrato pide cédulas, nombres, correos ni teléfonos. Las personas se identifican con el id del sistema de origen y se traducen con `map_codigo_fuente`.
- El ETL valida cada lote contra su contrato antes de guardarlo en `raw`. Si no cumple, el lote se rechaza completo y queda en `meta_lote` con estado RECHAZADO.

## Agregar una fuente nueva
1. Escribir el contrato y que lo apruebe el dueño del dato.
2. Crear su tabla en `raw` (el JSON se guarda tal cual en una columna `jsonb`).
3. Escribir su limpieza en `sql/3x_stg_<fuente>.sql`, que deja las filas con las mismas columnas de `stg` que ya usan las demás fuentes.
4. Cargar las equivalencias de códigos (tiendas, clientes, personas) en `map_codigo_fuente`.
5. Probar con un lote de ejemplo y activar la fuente en `config.yaml`.

`pedidos_wuala.v1.json` es un ejemplo de referencia, no un acuerdo vigente.
