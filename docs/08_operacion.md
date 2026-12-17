# 8. Operación: instalar, correr, programar, respaldar

## Instalar (una vez, en el PC con Google Drive)

Requisitos:

- Docker Desktop abierto (con WSL 2).
- Python 3.11 o superior ("Add to PATH" marcado al instalar).
- Google Drive para escritorio con la unidad `G:` y las unidades compartidas disponibles sin conexión o sincronizadas.

```powershell
# 1. Descomprimir el repositorio en C:\ihungo-etl (o clonarlo desde GitHub)
cd C:\ihungo-etl
# 2. Instalar: crea .env con claves al azar, levanta PostgreSQL, instala Python y crea la base
powershell -ExecutionPolicy Bypass -File scripts\instalar.ps1
```

Lo que hace `instalar.ps1`:

1. Verifica Docker y Python.
2. Crea `.env` desde `.env.example` con una clave de base de datos y una sal al azar.
3. Hace `docker compose up -d` y espera a que PostgreSQL esté sano.
4. Crea `.venv` e instala el paquete.
5. Ejecuta `ihungo-etl iniciar-base`.

> **Guarda una copia de `IHUNGO_SAL_CEDULA` fuera del PC** (por ejemplo en el gestor de contraseñas de la empresa). Sin ella, una base reconstruida tendría otros seudónimos y no cruzaría con análisis anteriores.

## Primera carga

```powershell
# Ver qué archivos leería y con qué prioridad (no toca la base)
.\.venv\Scripts\ihungo-etl correr --simular

# Probar con pocos archivos
.\.venv\Scripts\ihungo-etl correr --limite 5

# Carga completa (puede tardar: hay archivos de 100 MB)
powershell -ExecutionPolicy Bypass -File scripts\correr.ps1
```

Al final se imprime un resumen: filas por tabla, lotes por estado, resultado de cada regla de calidad e incidentes abiertos. El registro completo queda en `logs\corrida_AAAAMMDD_HHMM.log`.

## Día a día

| Tarea | Comando |
|---|---|
| Corrida incremental (solo lo nuevo o cambiado) | `powershell -File scripts\correr.ps1` |
| Releer todo | `powershell -File scripts\correr.ps1 --completo` |
| Solo una familia | `.\.venv\Scripts\ihungo-etl correr --familia allocator` |
| Estado de la base | `.\.venv\Scripts\ihungo-etl estado` |
| Recibir un lote JSON | `.\.venv\Scripts\ihungo-etl recibir-json archivo.json --contrato pedidos_wuala --transformar` |
| Respaldo | `powershell -File scripts\respaldar.ps1` (guarda los 14 más recientes en `respaldos\`) |
| Programar corrida + respaldo diario 6:30 a. m. | `powershell -File scripts\programar_tarea.ps1` |
| Reconstruir la base desde cero | `.\.venv\Scripts\ihungo-etl iniciar-base --forzar` y luego `correr` (los Excel no se tocan) |

## Qué revisar después de cada corrida

```sql
SELECT * FROM gobierno.vw_resumen_corrida LIMIT 5;                         -- ¿terminó OK?
SELECT * FROM gobierno.vw_incidentes_abiertos;                             -- ¿qué hay que atender?
SELECT * FROM control.conciliacion WHERE NOT dentro_umbral;                -- ¿algún pago no cuadra?
SELECT estado_carga, count(*) FROM dw.meta_lote GROUP BY 1;                -- lotes por estado
SELECT right(ubicacion, 90) FROM dw.meta_lote WHERE estado_carga = 'OMITIDO';   -- formatos aún no soportados
SELECT regla, count(*) FROM cuarentena.fila GROUP BY 1;                    -- por qué se apartaron filas
```

## Conectarse a la base

| Dato | Valor |
|---|---|
| Servidor | `127.0.0.1` |
| Puerto | `POSTGRES_PORT` de `.env` (5432) |
| Base | `POSTGRES_DB` (ihungo_dw) |
| Usuario / clave | los de `.env`, que es el dueño de la base, o un usuario creado con un rol (ver [Gobernanza](06_gobernanza.md#2-clasificación-y-acceso)) |

Sirve con DBeaver, pgAdmin, Power BI (conector PostgreSQL), Excel (Obtener datos → PostgreSQL) o Python (`psycopg`, `pandas.read_sql`).

## Problemas frecuentes

| Síntoma | Causa probable | Qué hacer |
|---|---|---|
| `No encuentro la carpeta G:\...` | Google Drive cerrado o la unidad compartida no está disponible | Abrir Drive para escritorio y esperar a que sincronice. |
| `Falta IHUNGO_DB_URL` / `IHUNGO_SAL_CEDULA debe tener al menos 16 caracteres` | No existe `.env` o está incompleto | Volver a correr `instalar.ps1` o copiar `.env.example` y completarlo. |
| `connection refused` | El contenedor está apagado | `docker compose up -d` (o abrir Docker Desktop). |
| Un archivo queda `RECHAZADO` | Está dañado, protegido o abierto en modo exclusivo | Ver el incidente en `gobierno.vw_incidentes_abiertos`; cerrar o reparar el archivo y volver a correr. |
| Un archivo queda `OMITIDO` | Su formato no corresponde a ninguna familia | Normal para formatos de segunda ola. Si debería cargarse, agregar o ajustar la familia ([Fuentes nuevas](07_fuentes_nuevas.md)). |
| CNC-01 falla | Un archivo de pago no cuadra con lo cargado | `SELECT * FROM control.conciliacion WHERE NOT dentro_umbral;` y revisar la cuarentena de ese lote. |
| La corrida termina `CON_DIFERENCIAS` | Falló una regla de BLOQUEO | Revisar incidentes antes de publicar cifras. |

## Llevarlo a un servidor más adelante

El mismo `docker-compose.yml` sirve en un servidor Linux o Windows de la red de ihungo. Hay que cambiar el puerto publicado de `127.0.0.1` a la IP interna, abrir el firewall solo a la red de la empresa y dar acceso con usuarios por rol. El ETL puede seguir en el PC que tiene `G:`, apuntando `IHUNGO_DB_URL` al servidor.
