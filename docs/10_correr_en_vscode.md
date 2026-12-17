# 10. Correrlo desde Visual Studio Code (paso a paso)

El repositorio trae la carpeta `.vscode/` lista. Tiene:

- tareas con nombre para cada acción;
- configuraciones de depuración (F5);
- las extensiones recomendadas.

No hace falta escribir comandos.

```mermaid
flowchart LR
  A["1. Instalar programas<br/>Docker, Python, VS Code"] --> B["2. Abrir la carpeta<br/>en VS Code"]
  B --> C["3. Tarea:<br/>1. Instalar"]
  C --> D["4. Tarea:<br/>2. Simular"]
  D --> E["5. Tarea:<br/>3. Prueba con 5 archivos"]
  E --> F["6. Tarea:<br/>4. Correr ETL"]
  F --> G["7. Consultar la base<br/>en VS Code"]
```

## 1. Programas que necesitas (una vez)

| Programa | Dónde | Nota |
|---|---|---|
| Docker Desktop | docker.com → Docker Desktop para Windows | Al instalar deja marcado "Use WSL 2". Ábrelo y espera a que diga *Engine running*. |
| Python 3.11 o superior | python.org → Downloads | Marca **"Add python.exe to PATH"** en la primera pantalla. |
| Visual Studio Code | code.visualstudio.com | |
| Google Drive para escritorio | ya lo tienes (unidad `G:`) | Las unidades compartidas deben estar sincronizadas. |

## 2. Abrir el proyecto

1. Descomprime `ihungo-etl-v0.1.zip` en `C:\ihungo-etl`. Si el repo ya está en GitHub, puedes usar *Clonar repositorio* en VS Code.
2. En VS Code: **Archivo → Abrir carpeta...** → `C:\ihungo-etl`.
3. Si pregunta *"¿Confía en los autores?"*, elige **Sí, confío**.
4. Abajo a la derecha aparece *"Esta área de trabajo tiene recomendaciones de extensiones"*. Elige **Instalar todas**:
   - **Python** y **Python Debugger**: para correr y depurar.
   - **Docker**: ver el contenedor de PostgreSQL.
   - **PostgreSQL** (de Microsoft): consultar la base dentro de VS Code.
   - **Markdown Preview Mermaid**: ver los diagramas de `docs/` con `Ctrl+Shift+V`.
   - **YAML**: editar la configuración.

## 3. Instalar (una vez)

1. Asegúrate de que Docker Desktop esté abierto.
2. Menú **Terminal → Ejecutar tarea...**.
3. Elige **`1. Instalar (una sola vez)`**.

En el panel de abajo verás los 5 pasos:

1. Revisión de requisitos.
2. Creación de `.env` con claves al azar.
3. Arranque de PostgreSQL.
4. Instalación de Python.
5. Creación de la base.

Termina con **"Listo"**.

> Abre el archivo `.env` y guarda una copia de `IHUNGO_SAL_CEDULA` en un lugar seguro (no lo compartas ni lo subas a Git).

Después, en la barra inferior de VS Code, haz clic en la versión de Python y elige la que dice **`.venv`**. Así VS Code usa el entorno del proyecto.

## 4. Correr el ETL

Todo desde **Terminal → Ejecutar tarea...**:

| Tarea | Para qué | Cuándo |
|---|---|---|
| `2. Simular: ver qué archivos leería` | Lista los archivos que encontraría en `G:`, su familia y su prioridad. **No toca la base.** | La primera vez, para revisar. |
| `3. Prueba con 5 archivos` | Carga solo 5 archivos de punta a punta. | Para confirmar que todo funciona. |
| `4. Correr ETL (incremental)` | La corrida normal: solo lee archivos nuevos o cambiados. Guarda el registro en `logs\`. | Siempre. También con **`Ctrl+Shift+B`**. |
| `5. Correr ETL completo (relee todo)` | Vuelve a leer todos los archivos. | Si cambiaste reglas de lectura. |
| `Estado de la base` | Filas por tabla, lotes, calidad e incidentes. | Para revisar. |
| `Recibir lote JSON` | Pide la ruta del archivo y el contrato, lo valida y lo carga. | Fuentes nuevas. |
| `Respaldar la base` | Copia de seguridad en `respaldos\`. | Antes de cambios grandes. |
| `Programar corrida diaria 6:30 a. m.` | Deja el ETL y el respaldo programados en Windows. | Una vez, cuando ya confíes en la carga. |
| `Pruebas automáticas` | Corre las pruebas del código. | Después de cambiar código. |
| `Regenerar modelo, gobernanza y documentación` | Actualiza el SQL y la documentación generada. | Después de cambiar `modelo/` o `gobierno/`. |
| `RECREAR la base desde cero` | Borra la base y la crea vacía (los Excel no se tocan). | Solo si quieres empezar de cero. |

Al final de cada corrida verás un resumen como este:

```
Corrida 1 terminada: OK

Tablas:
  dw.fact_pedido                   25.340
  dw.fact_turno                    13.121
  dw.fact_liquidacion               8.979
  ...
Calidad:
  CNC-01  PASA   0 de 3   Periodos cuyo total cargado no cuadra con el Excel
  ...
```

## 5. Depurar paso a paso (opcional)

1. Abre la vista **Ejecutar y depurar** (`Ctrl+Shift+D`).
2. Elige una configuración: `ETL: simular`, `ETL: correr (incremental)`, `ETL: correr una familia` (te deja escoger la familia), `ETL: estado` o `Pruebas (pytest)`.
3. Pulsa **F5**.

Puedes poner puntos de interrupción (clic a la izquierda del número de línea) en `ihungo_etl\*.py`, por ejemplo en `extractor.py`, para ver cada archivo que se lee. Las claves se toman de `.env` automáticamente.

## 6. Ver y consultar la base dentro de VS Code

1. Abre la extensión **PostgreSQL** (ícono del elefante en la barra izquierda) → **Add Connection**.
2. Llena los datos con los valores de tu `.env`:
   - **Server name:** `127.0.0.1`
   - **Port:** `5432`
   - **Database:** `ihungo_dw`
   - **User name:** `ihungo`
   - **Password:** el valor de `POSTGRES_PASSWORD`
3. Pulsa **Connect** y despliega los esquemas `dw`, `mart` y `gobierno`.
4. Clic derecho en la conexión → **New Query** y prueba:

```sql
SELECT * FROM mart.vw_kpi_pdv_quincena ORDER BY quincena_corte DESC, pedidos DESC;
SELECT * FROM gobierno.vw_diccionario WHERE tabla = 'fact_pedido';
SELECT * FROM gobierno.vw_incidentes_abiertos;
SELECT * FROM control.conciliacion;
```

Ejecuta la consulta con **`Ctrl+Shift+E`** o con el botón ▶.

En la extensión **Docker** (ícono de la ballena) ves el contenedor `ihungo-postgres`. Desde ahí puedes iniciarlo, detenerlo o ver sus registros.

## 7. Ver la documentación con diagramas

Abre cualquier archivo de `docs\` y pulsa **`Ctrl+Shift+V`** (o el ícono de vista previa arriba a la derecha). Los diagramas Mermaid se dibujan en la vista previa. Empieza por [`docs/README.md`](README.md).

## Si algo falla

| Mensaje | Solución |
|---|---|
| *"no se puede cargar ... la ejecución de scripts está deshabilitada"* | En la terminal de VS Code: `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` y responde `S`. |
| *"Docker Desktop no está corriendo"* | Abre Docker Desktop y espera *Engine running*. Luego tarea `Levantar PostgreSQL (Docker)`. |
| *"No encuentro la carpeta G:\..."* | Abre Google Drive para escritorio y espera a que sincronice. |
| *"python no se reconoce"* | Reinstala Python marcando *Add python.exe to PATH* y reinicia VS Code. |
| La tarea no aparece | Verifica que abriste la carpeta `C:\ihungo-etl` (la que contiene `.vscode`), no una subcarpeta. |

Más problemas y su solución: [8. Operación](08_operacion.md#problemas-frecuentes).
