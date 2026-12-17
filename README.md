# ihungo-etl

ETL de facturación y liquidación de ihungo. Lee los Excel históricos (2024-2026) de Google Drive y los lotes JSON de fuentes nuevas, y los consolida en PostgreSQL 16 con un modelo estrella (v2.2) y gobernanza de datos generada por el propio ETL.

**Documentación completa en [`docs/`](docs/README.md):**

- [arquitectura](docs/01_arquitectura.md);
- [flujo de datos y linaje por columna](docs/02_flujo_datos.md);
- [paso a paso](docs/03_paso_a_paso.md);
- [modelo](docs/04_modelo_datos.md);
- [diccionario](docs/05_diccionario_datos.md);
- [gobernanza](docs/06_gobernanza.md);
- [fuentes nuevas](docs/07_fuentes_nuevas.md);
- [operación](docs/08_operacion.md);
- [decisiones y pendientes](docs/09_decisiones_y_pendientes.md);
- [correrlo en Visual Studio Code](docs/10_correr_en_vscode.md), paso a paso con tareas de un clic.

## Reglas que el ETL nunca rompe

1. **Los Excel originales son de solo lectura.** El ETL solo los abre para leer: no los modifica, mueve ni borra.
2. **Los datos no salen de la red de ihungo.** PostgreSQL corre en este PC (Docker) y solo escucha en `127.0.0.1`.
3. **Las cédulas se seudonimizan** con HMAC-SHA256 y una sal secreta (`IHUNGO_SAL_CEDULA` en `.env`). Solo el rol `datos_personales` ve la cédula y el nombre.
4. **No se cargan** los archivos de USUARIOS ACTIVOS ni los temporales, copias o pruebas (ver `excluir_global` en `config/config.yaml`).
5. **Nada de datos en Git:** `.env`, `*.xlsx`, `*.csv`, `datos/`, `entrada/`, `logs/` y `respaldos/` están en `.gitignore`.

## Instalación (Windows, una vez)

> ¿Usas Visual Studio Code? Sigue [esta guía](docs/10_correr_en_vscode.md): todo se hace con tareas desde el menú **Terminal → Ejecutar tarea**.

Requisitos: Docker Desktop, Python 3.11 o superior y Google Drive para escritorio con la unidad `G:` sincronizada.

```powershell
git clone <url-del-repo> C:\ihungo-etl
cd C:\ihungo-etl
powershell -ExecutionPolicy Bypass -File scripts\instalar.ps1
```

El script crea `.env` con una clave y una sal al azar, levanta PostgreSQL en Docker, instala el paquete en `.venv` y crea la base (`ihungo-etl iniciar-base`).

> Guarda una copia de `IHUNGO_SAL_CEDULA` en un lugar seguro. Si se pierde, las cédulas nuevas tendrán otro seudónimo y ya no cruzarán con las cargadas.

## Uso

```powershell
.\.venv\Scripts\ihungo-etl correr --simular        # lista qué archivos leería y con qué prioridad, sin tocar la base
powershell -File scripts\correr.ps1                # corrida incremental (solo archivos nuevos o cambiados), log en logs\
powershell -File scripts\correr.ps1 --completo     # vuelve a leer todo
.\.venv\Scripts\ihungo-etl estado                  # filas por tabla, lotes, reglas de calidad e incidentes
.\.venv\Scripts\ihungo-etl recibir-json lote.json --contrato pedidos_wuala --transformar
powershell -File scripts\respaldar.ps1             # respaldo de la base en respaldos\
powershell -File scripts\programar_tarea.ps1       # corrida + respaldo diarios a las 6:30 a. m.
```

Opciones útiles de `correr`: `--familia allocator` (solo una familia), `--limite 5` (primeros 5 archivos), `--raiz-liquidaciones RUTA` (y `--raiz-historico`, `--raiz-facturacion`) para leer otra carpeta.

## Cómo funciona

| Paso | Dónde | Qué hace |
|---|---|---|
| 1. Inventario | `ihungo_etl/inventario.py` | Recorre las carpetas sin abrir los Excel. Clasifica cada archivo en familias y le da prioridad. Solo vuelve a leer un archivo si cambió (tamaño o fecha, luego huella SHA-256). Un archivo corregido reemplaza su carga anterior. |
| 2. Extracción | `ihungo_etl/extractor.py`, `lector_excel.py` | Encuentra la hoja y la fila de encabezado de cada familia y copia cada fila tal cual a `raw.<familia>` (JSON), con su lote, hoja y número de fila. |
| 3. Staging | `sql/3x_stg_*.sql` | Unifica los formatos de cada año en tablas tipadas (`stg.liquidacion`, `stg.turno`, `stg.pedido`, `stg.pdv`). |
| 4. Cuarentena | `sql/40_cuarentena.sql` | Las filas sin cédula, sin llave o con fecha inválida van a `cuarentena.fila` con su motivo. |
| 5. Dimensiones | `sql/50_dimensiones.sql` | Clientes, tiendas (historia tipo 2) y asociados (seudonimizados). |
| 7. Hechos | `sql/70_hechos.sql` | Deduplica por llave natural según la precedencia (VALIDACION > FACTURADOR > PAGO > CORRECCION > LIQUIDADOR > INFO > BASE) y carga. Los descartes quedan en `control.duplicado`. |
| 8. Cierre | `sql/80_lotes.sql` | Periodo, filas cargadas y rechazadas por lote; linaje; conciliación del total pagado de cada archivo contra lo cargado. |
| 9. Consumo | `sql/90_mart.sql` | Vistas listas para analizar, sin datos personales. |
| Calidad | `gobierno.ejecutar_reglas()` | 13 reglas; las que fallan abren incidentes en `gobierno.incidente`. |

### Familias de archivos (`config/familias.yaml`)

Cada familia dice en qué carpetas buscar, qué hoja, qué columnas debe tener el encabezado y a qué tabla `raw` va. **La primera columna requerida es la llave de fila:** las filas sin ese valor se toman como plantilla (fórmulas arrastradas) y se saltan.

| Familia | Fuente | Destino |
|---|---|---|
| `liq_quincenal` | hoja "Info - QUINCENAL" de los PAGO quincenales 2025+ | fact_liquidacion |
| `liq_quincenal_2024_domi`, `_alis` | hojas "Detallado domiciliario/alistador" de 2024 | fact_liquidacion |
| `allocator` | cualquier hoja con `id_disponibilidad` | fact_turno |
| `pedidos_wuala` | exportaciones con "Codigo pedido" (Facturador 2.0, pedidos x demanda) | fact_pedido |
| `pedidos_explat` | hojas "Explat" / "App.Wuala" | fact_pedido |
| `parametros` | hoja "Parametros" (catálogo de tiendas) | dim_pdv |

Pendiente (segunda ola): liquidaciones semanales Eje/Occ y Rest+360, facturación mensual (fact_facturacion), TARIFARIO (dim_tarifa), Easy Track, vehículos de apoyo y restaurantes.

### Fuentes nuevas (JSON por contrato)

Cada fuente nueva tiene un contrato en `contratos/` (JSON Schema + bloque `x-contrato`). `recibir-json` valida el lote completo: si no cumple, queda RECHAZADO con un incidente de tipo CONTRATO; si cumple, entra a `raw.json_<contrato>` y se integra en la siguiente corrida. Los códigos externos (tiendas, domiciliarios) se traducen con `dw.map_codigo_fuente`. Ver `contratos/README.md`.

## Consultar

Conexión: `127.0.0.1:5432`, base y usuario de `.env` (DBeaver, Power BI, Excel o `psql`).

```sql
SELECT * FROM mart.vw_kpi_pdv_quincena ORDER BY quincena_corte DESC, pedidos DESC;  -- tablero por tienda y quincena
SELECT * FROM mart.vw_base_regresion;              -- tienda x día: pedidos, turnos, horas, pago
SELECT * FROM gobierno.vw_diccionario;             -- qué significa cada columna
SELECT * FROM gobierno.vw_calidad_actual;          -- estado de las reglas de calidad
SELECT * FROM gobierno.vw_incidentes_abiertos;
SELECT * FROM control.conciliacion;                -- ¿cuadra cada archivo de pago con lo cargado?
```

Para darle acceso a un compañero, crea un usuario con el rol que le corresponde (`lector`, `analista` o `datos_personales`):

```powershell
docker exec -it ihungo-postgres psql -U ihungo -d ihungo_dw -c "CREATE ROLE ana LOGIN PASSWORD 'clave-segura' IN ROLE analista;"
```

Hoy la base solo acepta conexiones desde este PC. Abrirla a la red (cambiar `127.0.0.1` en `docker-compose.yml` y el firewall) es una decisión aparte.

## Desarrollo

```powershell
.\.venv\Scripts\pytest                                       # pruebas sin base de datos
$env:IHUNGO_TEST_DB_URL = "postgresql://...base_de_prueba"   # + pruebas de funciones SQL
.\.venv\Scripts\pytest
```

Las pruebas usan solo datos sintéticos. El modelo y la gobernanza se generan desde código: `python modelo/generar.py` (escribe `sql/01_dw.sql` y `docs/modelo_estrella.html`) y `python gobierno/generar.py` (escribe `sql/04_catalogo.sql` y `sql/05_permisos.sql`).

`iniciar-base --forzar` borra y recrea todos los esquemas del ETL (los Excel no se tocan; basta volver a correr).
