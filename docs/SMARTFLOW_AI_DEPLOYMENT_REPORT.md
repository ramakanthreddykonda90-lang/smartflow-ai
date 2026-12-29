# SmartFlow AI – GitHub & Render Free Deployment Report

**Report Date:** 2026-12-29  
**Deployment Scope:** React Static Site (`smartflow-frontend`), Java Spring Boot Free Docker Web Service (`smartflow-backend`), Python AI + Headless SUMO Free Docker Web Service (`smartflow-ai-service`), External Hosted MySQL 8 (`smartflow_ai`).

---

## 1. Deployment & Verification Status Summary

| Component | Cloud Deployment Status | Local Verification Status | Details |
| --- | --- | --- | --- |
| GitHub Repository (`ramakanthreddykonda90-lang/smartflow-ai`) | **PENDING APPROVAL** | **VERIFIED WORKING** | Local repo on `main` branch is committed cleanly with `.gitignore`/`.dockerignore` and `0` secrets; remote repository does not exist yet (`gh repo view` returned not found). Held before `gh repo create` so you can confirm **Public** vs **Private** visibility. |
| Render Blueprint (`render.yaml`) & Plan | **PENDING RENDER AUTH** | **READY** | Configured strictly for **Render Free tier only** (`static` + `plan: free` Docker Web Services, `npm install && npm run build`, publish `dist`, no paid workers, no private networking). Requires Render account login/authorization in Render Dashboard. |
| Frontend (`smartflow-frontend`) | **NOT DEPLOYED YET** | **VERIFIED WORKING** | Supports `VITE_API_BASE_URL`, SPA `_redirects` rewrite, and Guide Demonstration Mode (`OverviewPage.jsx`); Vite build succeeded (`0` ESLint errors, `0` hardcoded localhost URLs in `dist/assets/*.js`). |
| Spring Boot Backend (`smartflow-backend`) | **NOT DEPLOYED YET** | **VERIFIED WORKING** | Java 23 Spring Boot `mvn package` passed (`18/18` tests); binds `0.0.0.0:${PORT:8080}`, forwards `X-AI-Service-Token`, supports external MySQL (`smartflow_ai`, `maximum-pool-size: 3`), health checks at `/api/health/live` & `/api/health`. |
| Python AI + Headless SUMO (`smartflow-ai-service`) | **NOT DEPLOYED YET** | **VERIFIED WORKING** | Headless SUMO Docker image with `HEADLESS=true`, portable `checkpoint_meta.json`, and `AI_SERVICE_AUTH_TOKEN` middleware protecting `/simulation/*` and `/training/*`; `python -m pytest -v` passed (**31/31 tests**). |
| External Hosted MySQL 8 (`smartflow_ai`) | **BLOCKED (AWAITING CREDENTIALS)** | **READY** | Existing MySQL schema (`database/schema.sql`) and JPA entities preserved; no automatic PostgreSQL migration; requires user-entered hosted MySQL URL & credentials in Render Dashboard. |

---

## 2. Live URLs

- **Frontend URL:** *Pending Render deployment* (`https://smartflow-frontend.onrender.com`)
- **Backend URL:** *Pending Render deployment* (`https://smartflow-backend.onrender.com`)
- **Python AI Service URL:** *Pending Render deployment* (`https://smartflow-ai-service.onrender.com`, protected by `AI_SERVICE_AUTH_TOKEN`)
- **MySQL Connection Status:** *Awaiting external hosted MySQL 8 credentials entered in Render Dashboard*

---

## 3. Render Environment Variables (Separated by Category)

Never store passwords or tokens in `render.yaml` or GitHub. Configure variables in the **Render Dashboard → Service → Environment**:

### A. Automatically Generated Variables
- `PORT` — Automatically injected by Render on `smartflow-backend` and `smartflow-ai-service`.
- `AI_SERVICE_AUTH_TOKEN` (`generateValue: true` on `smartflow-ai-service`) — Shared automatically into `smartflow-backend` via `fromService` (`envVarKey: AI_SERVICE_AUTH_TOKEN`) so only the backend calls protected `/simulation/*` and `/training/*` routes over HTTPS.

### B. Public Service URL Variables (Enter After Render Creates Services)
- On **`smartflow-frontend` → Environment**:
  - `VITE_API_BASE_URL` = `https://<your-backend-service>.onrender.com` *(then trigger Manual Deploy on `smartflow-frontend` so Vite bakes the URL into `dist/`)*
- On **`smartflow-backend` → Environment**:
  - `AI_SERVICE_URL` = `https://<your-ai-service>.onrender.com`

### C. Private Database Credentials (Enter Securely in `smartflow-backend → Environment`)
1. Go to [dashboard.render.com](https://dashboard.render.com) → **`smartflow-backend`** → **Environment** → **Environment Variables**.
2. Add/update:
   - `SPRING_DATASOURCE_URL` = `jdbc:mysql://<HOST>:<PORT>/smartflow_ai?useSSL=true&requireSSL=true&serverTimezone=UTC`
   - `SPRING_DATASOURCE_USERNAME` = `<YOUR_MYSQL_USERNAME>`
   - `SPRING_DATASOURCE_PASSWORD` = `<YOUR_MYSQL_PASSWORD>`
3. Initialize tables once on your hosted MySQL instance without deleting existing data:
   ```bash
   mysql -h <HOST> -P <PORT> -u <YOUR_MYSQL_USERNAME> -p < database/schema.sql
   ```

### D. Internal Application Configuration
- **Backend (`smartflow-backend`)**: `SPRING_PROFILES_ACTIVE=mysql`, `DB_POOL_MAX_SIZE=3`, `CORS_ALLOWED_ORIGINS=https://*.onrender.com,http://localhost:5173`, `AI_SERVICE_CONNECT_TIMEOUT_SECONDS=15`, `AI_SERVICE_TIMEOUT_SECONDS=120`.
- **AI Service (`smartflow-ai-service`)**: `SUMO_HOME=/usr/share/sumo`, `SUMO_BINARY=sumo`, `HEADLESS=true`, `MODEL_DIR=/app/checkpoints`, `SUMO_CONFIG_PATH=/app/simulation/configuration/intersection.sumocfg`, `LOG_LEVEL=INFO`, `CORS_ALLOWED_ORIGINS=https://*.onrender.com,http://localhost:5173`.

---

## 4. Deployment Problems Identified & Fixes Implemented

1. **Public Free AI Service Protection**: Added `verify_service_token` HTTP middleware (`hmac.compare_digest` on `X-AI-Service-Token` / `Authorization: Bearer`) in `ai-service/app/main.py` plus automatic token forwarding in Spring Boot `WebConfig.java`, keeping `/health` open for Render health checks while locking down `/simulation/*` and `/training/*`.
2. **Render Free Tier Compatibility (`render.yaml`)**: Removed `plan: starter` and removed private network `hostport` references (not supported between Free web services); switched `smartflow-frontend`, `smartflow-backend`, and `smartflow-ai-service` to Free plans and configured `npm install && npm run build` + `dist` publish directory.
3. **External MySQL 8 Free-Tier Connection Pool**: Updated `application-mysql.yml` with `smartflow_ai` default DB name, TLS-friendly JDBC defaults, `maximum-pool-size: ${DB_POOL_MAX_SIZE:3}`, and non-fatal startup timeout (`initialization-fail-timeout: -1`).
4. **Python Docker Build Context & Portable Checkpoint Paths**: Fixed `ai-service/Dockerfile` (`dockerContext: .`) to bundle `simulation/` and `checkpoints/`, normalized `checkpoint_meta.json` to relative `dqn_ep00005.pt`, and added cross-OS path resolution in `CheckpointManager`.
5. **Frontend Production API & CORS Safety**: Supported `VITE_API_BASE_URL` in `client.js`, removed direct `localhost:8000` health calls in production (`SettingsPage.jsx`), added `_redirects`, and configured `.allowedOriginPatterns(...)` in `WebConfig.java`.
6. **Guide Demonstration Overview**: Added **Project Demonstration Overview** card on `OverviewPage.jsx` with real-time `WORKING` / `PARTIALLY WORKING` / `UNDER DEVELOPMENT` / `NOT AVAILABLE` badges.

---

## 5. Pre-Deployment Verification & APIs Tested Locally

- **Python (`ai-service/`)**: `python -m pytest -v` → **31 passed in 38.52s** (`/health`, `/simulation/status`, `/simulation/metrics`, `/training/status`, `/training/history`, `test_ai_service_token_enforcement` 401/200 checks, DQN unit checks, Fixed-Time checks, and live headless SUMO runs for all 6 scenarios).
- **Backend (`backend/`)**: `mvn package` → **BUILD SUCCESS** (`Tests run: 18, Failures: 0, Errors: 0`), `/api/health/live` and `/api/health` verified locally.
- **Frontend (`frontend/`)**: `npm run lint` → **0 errors** (9 pre-existing `set-state-in-effect` warnings); `VITE_API_BASE_URL=https://smartflow-backend.onrender.com npm run build` → **built in 2.08s**, `0` localhost refs in `dist/assets/*.js`.
- **Guide Demonstration Dashboard**: Verified locally in headless Chrome (`0` console/page/HTTP errors, `0` horizontal overflow).

---

## 6. Remaining Limitations (Render Free Tier)

1. **Free Tier RAM (512 MB) & CPU (0.1 CPU)**: Running CPU PyTorch + SUMO simultaneously on `smartflow-ai-service` (Free) is suitable for short demonstration runs (e.g., `180s`–`300s`), not multi-hundred-episode continuous DQN training. Large training runs should be performed locally where checkpoints are saved and committed to `checkpoints/`.
2. **Ephemeral Filesystem & Sleep Delays**: Free Render services sleep after 15 minutes of inactivity (~30–60s cold-start on first visit), and runtime-created model files reset on redeploy unless attached to persistent storage.
3. **Live Cloud Tests Pending**: Post-deployment URL tests (Phase 10) cannot run until you push to GitHub, connect Render, enter hosted MySQL credentials, and share the deployed URLs.

---

## 7. Next Steps to Deploy & Redeploy Later

### Deploy Now
1. **Push to GitHub** (confirm Public vs Private):
   - Public (matching top configuration): `gh repo create smartflow-ai --public --source=. --remote=origin --push`
   - Or Private (matching Phase 2 template): `gh repo create smartflow-ai --private --source=. --remote=origin --push`
2. **Deploy Blueprint in Render**: Open [dashboard.render.com](https://dashboard.render.com) → **New → Blueprint** → authorize GitHub repo `ramakanthreddykonda90-lang/smartflow-ai` → apply `render.yaml`.
3. **Enter URLs & MySQL Secrets**: Set `SPRING_DATASOURCE_*`, `AI_SERVICE_URL` on `smartflow-backend`, and `VITE_API_BASE_URL` on `smartflow-frontend`, then redeploy frontend & backend.

### Redeploy After Future Code Changes
```powershell
cd c:\Users\PRASAD\OneDrive\Documents\Desktop\trafficsignal\smartflow-ai
git add .
git commit -m "Update SmartFlow AI"
git push origin main
```
With `autoDeploy: true`, Render rebuilds modified services automatically after every push to `main`.
