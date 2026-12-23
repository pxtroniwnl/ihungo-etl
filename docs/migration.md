# Moving the database to a server

The database is not rebuilt on the server: the local one is **dumped and restored**, with all its layers (`raw`, `dw`, `gobierno`, `mart`…). The Excel files and the historical pipeline are not needed there.

> The dump contains national IDs, names and payments. Move it over a private channel, never through Git, and delete the copies you no longer need.

## 1. Before you start

- PostgreSQL **16 or newer** on the server, with the `pgcrypto` and `unaccent` extensions available (the `postgres:16` image has them).
- Free disk of several times the dump size (the 2026-12-22 dump is about 1.1 GB; allow 10 GB).
- The **same `IHUNGO_SAL_CEDULA`** as the local `.env`, handed over privately. With another salt, new records of a person would not match their history.
- Nobody loading data into the local database while it is copied.

## 2. Dump the local database

```powershell
powershell -File scripts\respaldar.ps1     # writes respaldos\ihungo_YYYYMMDD_HHMM.dump
```

Copy the `.dump` file to the server.

## 3. Prepare the server

Create `.env` from `.env.example` with a new password and the existing salt, then start PostgreSQL with this repository's compose file:

```bash
docker compose up -d
```

Roles do not travel inside the dump, so create them first (replace `ihungo` / `ihungo_dw` if your `.env` uses other names):

```bash
docker exec ihungo-postgres psql -U ihungo -d ihungo_dw -c "CREATE ROLE lector NOLOGIN; CREATE ROLE analista NOLOGIN; CREATE ROLE datos_personales NOLOGIN; CREATE ROLE etl_carga NOLOGIN; CREATE ROLE gobierno_admin NOLOGIN;"
```

## 4. Restore

```bash
docker cp ihungo_YYYYMMDD_HHMM.dump ihungo-postgres:/tmp/ihungo.dump
docker exec ihungo-postgres pg_restore -U ihungo -d ihungo_dw --no-owner -j 4 /tmp/ihungo.dump
docker exec ihungo-postgres rm /tmp/ihungo.dump
```

A single ignored error about the `public` schema is harmless. Anything else is not: stop and read it.

## 5. Verify

Run this on both databases; every number must match.

```sql
SELECT (SELECT count(*) FROM dw.fact_pedido)      AS pedidos,
       (SELECT count(*) FROM dw.fact_turno)       AS turnos,
       (SELECT count(*) FROM dw.fact_liquidacion) AS liquidacion,
       (SELECT count(*) FROM dw.fact_facturacion) AS facturacion,
       (SELECT sum(valor_pagado) FROM dw.fact_liquidacion) AS total_pagado,
       (SELECT sum(valor) FROM dw.fact_facturacion)        AS total_facturado,
       (SELECT count(*) FROM dw.meta_lote)        AS lotes;
```

## 6. Open access and switch over

- `docker-compose.yml` publishes the port on `127.0.0.1` only. For network access, bind it to the server's internal IP and allow only the company network in the firewall.
- Give people role-based users ([governance](governance.md#2-classification-and-access)), not the owner account.
- Set up backups on the server before retiring the local copy. `scripts/respaldar.ps1` is Windows-only.
- From then on the server is the only database that receives data. Keep the local one read-only until the server is confirmed.
