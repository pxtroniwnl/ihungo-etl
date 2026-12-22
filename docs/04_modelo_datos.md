<!-- Archivo GENERADO por docs/generar_docs.py. No editar a mano: cambia modelo/ o gobierno/ y vuelve a generar. -->

# 4. Modelo de datos (estrella v2.2)

El modelo sigue el estilo Kimball: **hechos** (lo que pasó, con cifras) rodeados de **dimensiones** (quién, dónde, cuándo, qué). Todas las tablas viven en el esquema `dw`. Cada hecho guarda además su linaje (`lote_id`, `sistema_origen`, `id_origen`, `hoja_origen`, `fila_origen`, `cargado_en`, `actualizado_en`).

La versión interactiva, con el diagrama dibujado a mano y el diccionario navegable, está en [`modelo_estrella.html`](modelo_estrella.html) (descárgala y ábrela en el navegador).

## Diagrama entidad-relación

Se muestran solo las llaves y algunas columnas clave para que el diagrama sea legible. Todas las columnas están en el [diccionario](05_diccionario_datos.md).

```mermaid
erDiagram
  dim_cliente {
    integer cliente_id PK
    varchar cod_comercio UK
  }
  dim_programa {
    smallint programa_id PK
    varchar programa UK
  }
  dim_fecha {
    integer fecha_id PK
    date fecha UK
  }
  dim_pdv {
    integer pdv_id PK
    varchar codigo_pdv UK
    date vigente_desde UK
  }
  fact_pedido {
    bigint pedido_id PK
    varchar codigo_pedido UK
    integer fecha_id FK
    integer cliente_id FK
    integer pdv_id FK
    smallint programa_id FK
    smallint servicio_id FK
    integer asociado_id FK
    integer asociado_alistador_id FK
    integer tarifa_id FK
  }
  fact_turno {
    bigint turno_id PK
    bigint id_disponibilidad UK
    integer fecha_id FK
    integer cliente_id FK
    integer pdv_id FK
    smallint programa_id FK
    smallint servicio_id FK
    integer asociado_id FK
    integer tarifa_id FK
  }
  fact_liquidacion {
    bigint liquidacion_id PK
    integer fecha_id FK
    integer cliente_id FK
    integer pdv_id FK
    smallint programa_id FK
    smallint servicio_id FK
    integer asociado_id FK
    integer tarifa_id FK
  }
  fact_facturacion {
    bigint facturacion_id PK
    integer fecha_id FK
    integer cliente_id FK
    integer pdv_id FK
    smallint programa_id FK
    smallint servicio_id FK
    integer tarifa_id FK
  }
  dim_servicio {
    smallint servicio_id PK
    varchar servicio UK
  }
  dim_asociado {
    integer asociado_id PK
    char cedula_hash UK
  }
  dim_tarifa {
    integer tarifa_id PK
  }
  meta_lote {
    integer lote_id PK
    char sha256 UK
  }
  map_codigo_fuente {
    integer mapeo_id PK
    varchar entidad UK
    varchar sistema_origen UK
    varchar codigo_externo UK
    date vigente_desde UK
  }
  dim_proveedor {
    integer proveedor_id PK
    varchar proveedor UK
  }
  pdv_proveedor {
    integer pdv_proveedor_id PK
    varchar codigo_pdv UK
    integer proveedor_id UK
    date vigente_desde UK
  }
  dim_fecha ||--o{ fact_pedido : "fecha_id"
  dim_cliente ||--o{ fact_pedido : "cliente_id"
  dim_pdv ||--o{ fact_pedido : "pdv_id"
  dim_programa ||--o{ fact_pedido : "programa_id"
  dim_servicio ||--o{ fact_pedido : "servicio_id"
  dim_asociado ||--o{ fact_pedido : "asociado_id"
  dim_asociado |o--o{ fact_pedido : "asociado_alistador_id"
  dim_tarifa ||--o{ fact_pedido : "tarifa_id"
  meta_lote ||--o{ fact_pedido : "lote_id"
  dim_fecha ||--o{ fact_turno : "fecha_id"
  dim_cliente ||--o{ fact_turno : "cliente_id"
  dim_pdv ||--o{ fact_turno : "pdv_id"
  dim_programa ||--o{ fact_turno : "programa_id"
  dim_servicio ||--o{ fact_turno : "servicio_id"
  dim_asociado ||--o{ fact_turno : "asociado_id"
  dim_tarifa ||--o{ fact_turno : "tarifa_id"
  meta_lote ||--o{ fact_turno : "lote_id"
  dim_fecha ||--o{ fact_liquidacion : "fecha_id"
  dim_cliente ||--o{ fact_liquidacion : "cliente_id"
  dim_pdv ||--o{ fact_liquidacion : "pdv_id"
  dim_programa ||--o{ fact_liquidacion : "programa_id"
  dim_servicio ||--o{ fact_liquidacion : "servicio_id"
  dim_asociado ||--o{ fact_liquidacion : "asociado_id"
  dim_tarifa ||--o{ fact_liquidacion : "tarifa_id"
  meta_lote ||--o{ fact_liquidacion : "lote_id"
  dim_fecha ||--o{ fact_facturacion : "fecha_id"
  dim_cliente ||--o{ fact_facturacion : "cliente_id"
  dim_pdv ||--o{ fact_facturacion : "pdv_id"
  dim_programa ||--o{ fact_facturacion : "programa_id"
  dim_servicio ||--o{ fact_facturacion : "servicio_id"
  dim_tarifa ||--o{ fact_facturacion : "tarifa_id"
  meta_lote ||--o{ fact_facturacion : "lote_id"
```

## Tablas

| Tabla | Tipo | Una fila es | Para qué sirve | Dueño |
|---|---|---|---|---|
| [`dw.dim_cliente`](05_diccionario_datos.md#dwdim_cliente) | Dimensión | 1 fila = 1 comercio | La lista de empresas a las que se les presta el servicio, cada una escrita una sola vez. | Comercial |
| [`dw.dim_programa`](05_diccionario_datos.md#dwdim_programa) | Dimensión | 1 fila = 1 línea de negocio | El tipo de negocio. Cada programa cobra y paga con reglas distintas. | Comercial |
| [`dw.dim_fecha`](05_diccionario_datos.md#dwdim_fecha) | Dimensión | 1 fila = 1 día | Un calendario: una fila por día que dice en qué semana, quincena y tipo de día cae. | Facturación |
| [`dw.dim_pdv`](05_diccionario_datos.md#dwdim_pdv) | Dimensión | 1 fila = 1 punto de venta (versión vigente) | La lista oficial de tiendas. Cada tienda queda escrita una sola vez, aunque en los Excel aparezca de 4 formas. | Operaciones |
| [`dw.fact_pedido`](05_diccionario_datos.md#dwfact_pedido) | Hecho | 1 fila = 1 pedido (codigo_pedido) | Cada pedido entregado (o intentado): cuándo, dónde, quién lo llevó, cuánto tardó y cuánto se cobró. | Operaciones |
| [`dw.fact_turno`](05_diccionario_datos.md#dwfact_turno) | Hecho | 1 fila = 1 turno del Allocator (id_disponibilidad) | Cada turno de trabajo: a qué hora debía empezar y terminar la persona, a qué hora lo hizo de verdad, y cuánto vale ese tiempo. | Operaciones |
| [`dw.fact_liquidacion`](05_diccionario_datos.md#dwfact_liquidacion) | Hecho | 1 fila = 1 asociado × 1 día × 1 PDV × 1 programa | Lo que se le pagó a cada persona, por día y por tienda. | Nómina / Liquidaciones |
| [`dw.fact_facturacion`](05_diccionario_datos.md#dwfact_facturacion) | Hecho | 1 fila = 1 cliente × 1 PDV × 1 periodo × 1 concepto | Lo que se le cobró a cada cliente, por tienda, periodo y concepto (pedidos, horas, mensualidad…). | Facturación |
| [`dw.dim_servicio`](05_diccionario_datos.md#dwdim_servicio) | Dimensión | 1 fila = 1 servicio | Qué hace la persona: entrega en moto, entrega en carro o alista pedidos en tienda. | Operaciones |
| [`dw.dim_asociado`](05_diccionario_datos.md#dwdim_asociado) | Dimensión | 1 fila = 1 persona | Las personas que trabajan. Es la única tabla con datos personales, y por eso tiene candado. | Talento humano / Nómina |
| [`dw.dim_tarifa`](05_diccionario_datos.md#dwdim_tarifa) | Dimensión | 1 fila = 1 combinación comercio × programa × servicio × tipo de día × jornada, por periodo de vigencia | La lista de precios, con fechas. Dice cuánto valía un pedido o una hora en un día dado. | Comercial / Facturación |
| [`dw.meta_lote`](05_diccionario_datos.md#dwmeta_lote) | Metadatos | 1 fila = 1 lote recibido | El registro de cada entrega de datos (un Excel, un JSON o una llamada a una API): de dónde vino, con qué contrato y si se cargó bien. | Gobierno de datos |
| [`dw.map_codigo_fuente`](05_diccionario_datos.md#dwmap_codigo_fuente) | Metadatos | 1 fila = 1 código externo de un sistema, por periodo de vigencia | El traductor de códigos: cada sistema llama distinto a la misma tienda, cliente o persona, y esta tabla dice que todos son el mismo. | Gobierno de datos |
| [`dw.dim_proveedor`](05_diccionario_datos.md#dwdim_proveedor) | Dimensión | 1 fila = 1 proveedor | Las empresas que prestan el servicio de entrega en las tiendas (Wuala y otros operadores). | Operaciones |
| [`dw.pdv_proveedor`](05_diccionario_datos.md#dwpdv_proveedor) | Dimensión | 1 fila = 1 tienda × 1 proveedor × 1 vigencia | Qué proveedores atienden cada tienda y desde cuándo. Una tienda puede tener varios a la vez. | Operaciones |

## Reglas del modelo

- **Miembro desconocido (-1).** Cada dimensión tiene una fila `-1`. Si un hecho no logra resolver su tienda, cliente o asociado, apunta a `-1` en vez de perderse; las reglas INT-01 e INT-02 cuentan cuántos quedaron así.
- **Llaves naturales.** `fact_pedido.codigo_pedido` y `fact_turno.id_disponibilidad` son únicas: un pedido o turno existe una sola vez aunque llegue en diez archivos. `fact_liquidacion` no tiene llave natural; se deduplica por (asociado, día, tienda, servicio).
- **Historia de tiendas (SCD tipo 2).** Si cambia el nombre, zona, ciudad, regional o centro de costos de una tienda, se cierra la versión vigente (`vigente_hasta`) y se abre otra. Los hechos apuntan a la versión vigente en su fecha.
- **Tarifas con vigencia.** `dim_tarifa` guarda cada tarifa con `vigente_desde` / `vigente_hasta`; VIG-01 impide solapes.
- **Seudonimización.** La cédula nunca está en los hechos: se convierte en `cedula_hash` (HMAC-SHA256 con sal secreta) y en `asociado_id`. La cédula en claro solo vive en `dim_asociado.cedula`, visible solo para el rol `datos_personales`.
- **Calendario.** `dim_fecha` cubre 2023-2027, con festivos de Colombia (Ley Emiliani) y la quincena de corte de Olímpica (Q1 = 26 del mes anterior al 10; Q2 = 11 al 25).
