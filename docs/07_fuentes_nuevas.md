# 7. Ingestar fuentes nuevas

La base está pensada para seguir recibiendo datos: diarios, semanales o mensuales, de Excel nuevos, de lotes JSON o de APIs. Todas las fuentes siguen el mismo camino: **lote → raw → stg → dw**, con su linaje y su gobernanza.

## Caso 1. Llegan más Excel con un formato que ya existe

No hay que hacer nada. Basta con dejarlos en las carpetas de Drive. La próxima corrida los detecta (archivo nuevo o cambiado), los clasifica en su familia y los integra. Si un archivo ya cargado se corrige, su versión anterior se reemplaza sola.

## Caso 2. Un Excel con un formato nuevo

1. Agregar una familia en `config/familias.yaml`:

   ```yaml
   - id: liq_semanal_eje
     descripcion: Pago semanal Eje y Occidente
     raiz: liquidaciones
     rutas: ['pago olimpica semanal eje y occ']
     hoja: '^detallado$'
     requeridas: [cedula, fecha, valor_a_pagar]   # la primera es la llave de fila
     tabla_raw: raw.liq_semanal_eje
     sistema_origen: DRIVE_LIQUIDACION
     destino: [fact_liquidacion]
   ```

2. Probar sin tocar la base: `ihungo-etl correr --simular --familia liq_semanal_eje`.
3. Agregar su rama al SQL de staging correspondiente (por ejemplo, un `UNION ALL` más en `sql/30_stg_liquidacion.sql`). Debe dejar las mismas columnas que las otras fuentes.
4. Si el formato trae subtotales, conciliarlos como en el formato 2024.
5. `ihungo-etl correr --familia liq_semanal_eje` y revisar `control.conciliacion` y `gobierno.vw_calidad_actual`.

## Caso 3. Una fuente JSON o API (por contrato)

```mermaid
flowchart LR
  A["1. Escribir el contrato<br/>contratos/nombre.v1.json"] --> B["2. Aprobación<br/>del dueño del dato"]
  B --> C["3. Tabla raw.json_nombre<br/>(se crea sola)"]
  C --> D["4. Rama en sql/3x_stg_*.sql<br/>mismas columnas de stg"]
  D --> E["5. Equivalencias en<br/>dw.map_codigo_fuente"]
  E --> F["6. Probar con un lote<br/>recibir-json --transformar"]
  F --> G["7. Programar la entrega"]
```

**El contrato** (`contratos/pedidos_wuala.v1.json` es el ejemplo de referencia) es un JSON Schema más un bloque `x-contrato`:

```json
"x-contrato": {
  "nombre": "pedidos_wuala",
  "version": "1.0.0",
  "sistema_origen": "APP_WUALA",
  "dueno_del_dato": "Operaciones",
  "frecuencia": "diaria, antes de las 6:00 a. m. (Bogotá)",
  "llave_natural": ["codigo_pedido"],
  "destino": "dw.fact_pedido",
  "manda_sobre": ["DRIVE_EXCEL"],
  "campos_pii": [],
  "rechazo": "Si el lote no cumple el esquema, se rechaza completo."
}
```

**Recibir un lote:**

```powershell
.\.venv\Scripts\ihungo-etl recibir-json C:\ihungo-etl\entrada\pedidos_20261216.json --contrato pedidos_wuala --transformar
```

- **Si no cumple** (campo faltante, fecha mal escrita, valor fuera del catálogo), el lote queda `RECHAZADO`, se abre un incidente de CONTRATO con el detalle y el comando termina con código 2.
- **Si cumple**, entra a `raw.json_pedidos_wuala` con prioridad 95 (manda sobre los Excel). Con `--transformar` se integra de inmediato; si no, en la siguiente corrida.
- **Si el mismo archivo llega dos veces** (misma huella), no se hace nada.

**Traducción de códigos.** Cada sistema llama distinto a la misma tienda o persona. `dw.map_codigo_fuente` dice que el código externo `X` del sistema `Y` es la tienda `pdv_id` o el asociado `asociado_id`. Los contratos nunca piden cédulas: las personas llegan con el id de su sistema y se traducen aquí.

```sql
INSERT INTO dw.map_codigo_fuente (entidad, sistema_origen, codigo_externo, id_interno, vigente_desde, estado, aprobado_por)
VALUES ('PDV', 'APP_WUALA', 'TND-0022', (SELECT pdv_id FROM dw.dim_pdv WHERE codigo_pdv = '22' AND vigente_hasta IS NULL), '2026-12-01', 'APROBADO', 'Responsable de datos');
```

**Versiones del contrato.** Un campo nuevo opcional sube la versión menor (1.1.0). Quitar o cambiar un campo sube la mayor (2.0.0): se crea `nombre.v2.json` y se avisa al dueño antes de activarlo.

## Caso 4. Una API que hay que consultar

El patrón es el mismo: un script descarga la respuesta, la guarda como archivo en la carpeta de entrada y llama a `recibir-json`. Así cada llamada queda como un lote con huella, linaje y validación. Se programa igual que la corrida diaria.
