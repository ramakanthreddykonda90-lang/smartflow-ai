# External MySQL Database Setup for SmartFlow AI on Render

Render offers managed **PostgreSQL** rather than managed **MySQL**. To preserve the existing MySQL 8.0 schema ([database/schema.sql](../database/schema.sql)) and Spring Data JPA entities without migrating to PostgreSQL, connect an external hosted MySQL 8.0 database (for example Aiven for MySQL, Railway MySQL, Clever Cloud, or DigitalOcean Managed MySQL).

---

## 1. Required Connection Details (User-Supplied)

Never commit credentials to GitHub or `render.yaml`. Configure these environment variables on the **`smartflow-backend`** Render service:

| Environment Variable | Example Value / Format | Purpose |
| --- | --- | --- |
| `SPRING_PROFILES_ACTIVE` | `mysql` | Activates [application-mysql.yml](../backend/src/main/resources/application-mysql.yml) |
| `SPRING_DATASOURCE_URL` | `jdbc:mysql://<HOST>:<PORT>/<DATABASE>?useSSL=true&requireSSL=true&serverTimezone=UTC` | External hosted MySQL 8.0 JDBC URL |
| `SPRING_DATASOURCE_USERNAME` | `<YOUR_MYSQL_USER>` | Database username |
| `SPRING_DATASOURCE_PASSWORD` | `<YOUR_MYSQL_PASSWORD>` | Database password |

*(Note: If deploying from `MYSQL_HOST`, `MYSQL_PORT`, `MYSQL_DATABASE`, `MYSQL_USER`, and `MYSQL_PASSWORD` instead of `SPRING_DATASOURCE_URL`, `application-mysql.yml` also supports those variables automatically.)*

---

## 2. Schema Initialization & Record Preservation

- Initialize tables on a fresh database safely (existing tables and records are preserved because `schema.sql` uses `CREATE TABLE IF NOT EXISTS` and JPA uses `hibernate.ddl-auto=update`):
  ```bash
  mysql -h <HOST> -P <PORT> -u <YOUR_MYSQL_USER> -p < <path-to-repo>/database/schema.sql
  ```
- Existing records in `simulation_runs`, `traffic_metrics`, `traffic_scenarios`, `scenario_incidents`, and `training_episodes` are never dropped or overwritten by Spring Boot startup.

---

## 3. Verifying Database Connectivity After Deployment

1. Check `GET https://<smartflow-backend>.onrender.com/api/health`.
2. Confirm `"database": { "reachable": true, "product": "MySQL", ... }`.
3. Open the **Dashboard** on the public frontend and verify **Database Persistence** shows `WORKING` (instead of `PARTIALLY WORKING` H2 fallback).
4. Run one simulation and confirm it persists across a backend restart in **Experiment History**.
