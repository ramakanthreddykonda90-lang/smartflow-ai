# External MySQL 8 Database Setup for SmartFlow AI on Render

Render provides managed **PostgreSQL**, not managed **MySQL**. To preserve the existing MySQL 8.0 schema ([database/schema.sql](../database/schema.sql)), database name (`smartflow_ai`), and Spring Data JPA entities without migrating to PostgreSQL, connect an external hosted MySQL 8.0 database (free tiers exist on providers such as Aiven, Clever Cloud, Filess.io, or TiDB Serverless / MySQL-compatible cloud instances).

---

## 1. Where to Enter Credentials in the Render Dashboard

1. Open [dashboard.render.com](https://dashboard.render.com) → select **`smartflow-backend`** → **Environment** in the left menu.
2. Under **Environment Variables**, enter your private credentials (never commit these to GitHub or `render.yaml`):

| Environment Variable | Example Value / Format | Category |
| --- | --- | --- |
| `SPRING_PROFILES_ACTIVE` | `mysql` | Internal config |
| `SPRING_DATASOURCE_URL` | `jdbc:mysql://<HOST>:<PORT>/smartflow_ai?useSSL=true&requireSSL=true&serverTimezone=UTC` | Private DB credential |
| `SPRING_DATASOURCE_USERNAME` | `<YOUR_MYSQL_USERNAME>` | Private DB credential |
| `SPRING_DATASOURCE_PASSWORD` | `<YOUR_MYSQL_PASSWORD>` | Private DB credential |
| `DB_POOL_MAX_SIZE` | `3` | Internal config (small pool for free tier) |

---

## 2. Schema Preservation & Safe Initialization

- Run [database/schema.sql](../database/schema.sql) once on your external MySQL server (uses `CREATE DATABASE IF NOT EXISTS smartflow_ai` and `CREATE TABLE IF NOT EXISTS ...` so existing tables and rows are never overwritten):
  ```bash
  mysql -h <HOST> -P <PORT> -u <YOUR_MYSQL_USERNAME> -p < database/schema.sql
  ```
- [application-mysql.yml](../backend/src/main/resources/application-mysql.yml) uses `hibernate.ddl-auto: update`, `maximum-pool-size: ${DB_POOL_MAX_SIZE:3}`, and `initialization-fail-timeout: -1` so startup handles transient DB cold-starts gracefully and never deletes existing records.

---

## 3. Verifying Database Access After Deployment

1. Open `https://<your-backend-service>.onrender.com/api/health`.
2. Confirm `"database": { "reachable": true, "product": "MySQL", ... }`.
3. Open the frontend Dashboard → confirm **Database Persistence** displays **`WORKING`**.
4. Run a simulation and verify the saved record appears in **Experiment History**.
