# Documentación de ihungo-etl

Todo lo que hay que saber del ETL de facturación y liquidación de ihungo: de dónde sale cada dato, cómo entra, a dónde va, cómo se consulta y cómo se gobierna. Los diagramas están en Mermaid, así que GitHub los muestra dibujados.

| # | Documento | Qué responde |
|---|---|---|
| 1 | [Arquitectura](01_arquitectura.md) | ¿Qué piezas hay, por qué así, qué capas tiene la base, qué stack usa y cómo se protegen los datos? |
| 2 | [Flujo de datos](02_flujo_datos.md) | ¿De dónde sale cada dato, cómo entra, a qué columna va (linaje por columna) y cómo sale? |
| 3 | [Paso a paso del ETL](03_paso_a_paso.md) | ¿Qué hace cada paso de una corrida: inventario, extracción, staging, cuarentena, dimensiones, hechos, conciliación, calidad? |
| 4 | [Modelo de datos](04_modelo_datos.md) | Diagrama entidad-relación de la estrella y reglas del modelo. *(generado)* |
| 5 | [Diccionario de datos](05_diccionario_datos.md) | Las 208 columnas: tipo, llave, clasificación, descripción y regla. *(generado)* |
| 6 | [Gobernanza de datos](06_gobernanza.md) | Dueños, clasificación y acceso, calidad, linaje, incidentes, contratos y monitoreo. |
| 6b | [Catálogo de gobierno](06b_catalogo_gobierno.md) | Dominios, glosario de KPI, las 13 reglas de calidad, roles y matriz de acceso por columna. *(generado)* |
| 7 | [Fuentes nuevas](07_fuentes_nuevas.md) | Cómo ingestar más Excel, formatos nuevos, lotes JSON por contrato y APIs. |
| 8 | [Operación](08_operacion.md) | Instalar, correr, programar, respaldar, revisar y resolver problemas. |
| 9 | [Decisiones y pendientes](09_decisiones_y_pendientes.md) | Qué se decidió, qué falta decidir y qué viene en la segunda ola. |
| 10 | [Correrlo en Visual Studio Code](10_correr_en_vscode.md) | Paso a paso con tareas de un clic, depuración y consultas a la base dentro de VS Code. |

Páginas visuales (descárgalas y ábrelas en el navegador):

- [`modelo_estrella.html`](modelo_estrella.html): diagrama del modelo, gobernanza y diccionario navegable.
- [`arquitectura_etl.html`](arquitectura_etl.html): arquitectura y paso a paso, con diagramas.

## Mapa rápido

```mermaid
flowchart LR
  A["Excel en Google Drive<br/>(solo lectura)"] --> B["Python<br/>inventario + extracción"]
  J["Lotes JSON<br/>(contratos)"] --> B
  B --> C[("PostgreSQL 16<br/>raw → stg → dw")]
  C --> D["mart<br/>vistas de consumo"]
  C --> E["gobierno<br/>diccionario, calidad,<br/>linaje, incidentes"]
  D --> F["Power BI · Excel · SQL · Python"]
```

## Mantener la documentación al día

Los documentos 4, 5 y 6b se generan desde el código:

```powershell
python modelo/generar.py      # sql/01_dw.sql y docs/modelo_estrella.html
python gobierno/generar.py    # sql/04_catalogo.sql y sql/05_permisos.sql
python docs/generar_docs.py   # docs/04, 05 y 06b
```

Los demás se editan a mano cuando cambia el comportamiento del ETL. La regla es que **ningún cambio de código entra sin su cambio de documentación**.
