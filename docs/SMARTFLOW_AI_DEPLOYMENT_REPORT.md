# SmartFlow AI – GitHub & Render Free Deployment Report

**Report Date:** 2026-12-29  
**GitHub Repository:** `https://github.com/ramakanthreddykonda90-lang/smartflow-ai` (`PUBLIC`, branch `main`)

---

## 1. Live Deployment & Verification Status

| Component | Cloud Status | URL / Target | Verification Evidence |
| --- | --- | --- | --- |
| **Python AI + Headless SUMO Service** (`smartflow-ai-service`) | **VERIFIED WORKING (LIVE ON RENDER)** | `https://smartflow-ai-service-360k.onrender.com` | `GET /` (`HTTP 200`), `GET /health` (`HTTP 200`, SUMO `1.18.0` headless, PyTorch `2.16.0+cpu`, NumPy `2.4.6`, `checkpoint_exists: true`, `dqn_ep00005.pt`), `GET /health/live` (`HTTP 200`), `GET /health/ready` (`HTTP 200`), `GET /simulation/scenarios` (`HTTP 401` without token). |
| **Spring Boot Backend** (`smartflow-backend`) | **VERIFIED WORKING (LIVE ON RENDER)** | `https://smartflow-backend-ekt4.onrender.com` | `GET /api/health/live` (`HTTP 200`, port `10000`), `GET /api/health` (`HTTP 200`, MySQL `8.4.13-13`, `aiServiceStatus: "ok"`), `GET /api/system/status` (`HTTP 200`), `CORS` verified with `Origin: https://smartflow-frontend.onrender.com` (`Access-Control-Allow-Origin` returned, no wildcard credentials). |
| **External Hosted MySQL 8** | **VERIFIED WORKING (LIVE)** | Configured in Render Dashboard | Live backend confirmed connected to `MySQL 8.4.13-13`; persisted experiments `#1` (`Normal`, DQN, 60s), `#2` (`Accident`, DQN, 120s, 4 completed trips, `120.0 veh/hr`), and `#4` (`Normal`, Fixed-Time, 120s, 0.38s wait, `240.0 veh/hr`) plus periodic `traffic_metrics` rows. |
| **React + Vite Frontend** (`smartflow-frontend`, Render Static Site) | **CODE FIXED & PUSHED (LIVE RENDER URL UNVERIFIED BY TOOL)** | Render Static Site URL (check Render Dashboard → `smartflow-frontend` top link) | Production `dist/` build verified locally (`vite preview` on `http://localhost:5173`) against the **live** Render backend + AI + MySQL stack with `0` console/page/HTTP errors; **Note:** `https://smartflow-frontend.onrender.com` belongs to a different Render project (`Next.js`), so the user must open/redeploy their actual `smartflow-frontend-<suffix>.onrender.com` Static Site in Render Dashboard. |

---

## 2. Root Causes Found & Fixed

1. **Spring Boot CORS Rejecting Browser Requests (`HTTP 403 Invalid CORS request`)**
   - *Cause:* `WebConfig.java` previously enabled `allowCredentials(true)` while relying on raw `CORS_ALLOWED_ORIGINS` (any trailing `/`, quotes, or Render random static-site subdomain mismatch caused Spring Boot to return `403 Invalid CORS request`, making the browser show `Server offline` and all status cards `NOT AVAILABLE`).
   - *Fix:* Updated [WebConfig.java](../backend/src/main/java/com/smartflow/backend/config/WebConfig.java) and [application.yml](../backend/src/main/resources/application.yml) to normalize trailing slashes/quotes, keep `.allowCredentials(false)` (no cookies used by browser `fetch`), and permit Render static site origin patterns (`https://*.onrender.com`) alongside `http://localhost:5173`. Verified via `CorsConfigTest` and live `curl`/Python probe against `smartflow-backend-ekt4.onrender.com`.
2. **Short Frontend Fetch Timeouts (`4s–6s`) on Render Free Cold-Starts (`30–50s`)**
   - *Cause:* `frontend/src/api/client.js` aborted `/system/status`, `/dashboard/summary`, `/simulations/status`, and `/health` after `4–6s`, causing the UI to display `Server offline` while Free-tier Render services were waking up. Moreover, omitting `VITE_API_BASE_URL` during a Static Site build caused `/api/...` calls to hit the SPA HTML rewrite silently.
   - *Fix:* Increased timeouts in [client.js](../frontend/src/api/client.js) (`25s–30s` status/read, `45s` start/stop), added HTML-instead-of-JSON detection, added `"Connecting to server..."` initial state in [Sidebar.jsx](../frontend/src/components/Sidebar.jsx) and [OverviewPage.jsx](../frontend/src/pages/OverviewPage.jsx), and committed secret-free [frontend/.env.production](../frontend/.env.production) (`VITE_API_BASE_URL=https://smartflow-backend-ekt4.onrender.com`, whitelisted in `.gitignore`) so production builds default to the live backend cleanly while still allowing Render env var overrides.
3. **`Details not found` (`404`) at AI Service Root URL (`/`)**
   - *Cause:* The FastAPI service was running healthy, but `GET /`, `GET /health/live`, and `GET /health/ready` were unimplemented.
   - *Fix:* Added `GET /`, `GET /health/live`, and `GET /health/ready` (checking SUMO binary, SUMO config/network/route files, PyTorch, NumPy, and checkpoint metadata) in [health.py](../ai-service/app/api/health.py) while keeping `/simulation/*` and `/training/*` protected by `AI_SERVICE_AUTH_TOKEN` in [main.py](../ai-service/app/main.py).
4. **Live Simulation Scenario Selection & DQN Action Visibility**
   - *Fix:* Added a **Traffic Scenario** dropdown and **Recent Signal Decisions (DQN / Controller)** live panel displaying `recent_actions` in [LiveSimulationPage.jsx](../frontend/src/pages/LiveSimulationPage.jsx), alongside the dedicated **Traffic Scenarios** page.

---

## 3. Exact Render Environment Variables Per Service

*(Enter secret values only in Render Dashboard → Service → Environment; never commit them to GitHub.)*

### A. `smartflow-frontend` (Render Free Static Site)
- `VITE_API_BASE_URL` = `https://smartflow-backend-ekt4.onrender.com`

### B. `smartflow-backend` (Render Free Docker Web Service)
- `SPRING_PROFILES_ACTIVE` = `mysql`
- `SPRING_DATASOURCE_URL` = `jdbc:mysql://<HOST>:<PORT>/smartflow_ai?useSSL=true&requireSSL=true&serverTimezone=UTC`
- `SPRING_DATASOURCE_USERNAME` = `<YOUR_MYSQL_USER>`
- `SPRING_DATASOURCE_PASSWORD` = `<YOUR_MYSQL_PASSWORD>`
- `DB_POOL_MAX_SIZE` = `3`
- `AI_SERVICE_URL` = `https://smartflow-ai-service-360k.onrender.com`
- `AI_SERVICE_AUTH_TOKEN` = `<SAME_TOKEN_AS_AI_SERVICE>`
- `CORS_ALLOWED_ORIGINS` = `https://<YOUR_FRONTEND_SUBDOMAIN>.onrender.com,https://*.onrender.com,http://localhost:5173`
- `AI_SERVICE_CONNECT_TIMEOUT_SECONDS` = `25`
- `AI_SERVICE_TIMEOUT_SECONDS` = `120`

### C. `smartflow-ai-service` (Render Free Docker Web Service)
- `AI_SERVICE_AUTH_TOKEN` = `<SAME_TOKEN_AS_BACKEND>` (auto-generated by Render Blueprint)
- `SUMO_HOME` = `/usr/share/sumo`
- `SUMO_BINARY` = `sumo`
- `HEADLESS` = `true`
- `MODEL_DIR` = `/app/checkpoints`
- `SUMO_CONFIG_PATH` = `/app/simulation/configuration/intersection.sumocfg`
- `CORS_ALLOWED_ORIGINS` = `https://smartflow-backend-ekt4.onrender.com,https://*.onrender.com`

---

## 4. Test Results (After Latest Fixes)

- **Python (`ai-service/`, `python -m pytest -v`)**: **31 passed in 46.74s** (root/live/ready/docs/health endpoints, token auth enforcement, DQN agent, Fixed-Time controller, TraCI safety transitions, and headless SUMO runs for all 6 scenarios).
- **Backend (`backend/`, `mvn package`)**: **Tests run: 20, Failures: 0, Errors: 0, Skipped: 0** (`CorsConfigTest`, `SimulationServiceTest`, `ComparisonCalculationTest`, JPA repository tests).
- **Frontend (`frontend/`)**: `npm run lint` → **0 errors** (9 existing `set-state-in-effect` warnings); `npm run build` → succeeded (`3.37s`, baked `https://smartflow-backend-ekt4.onrender.com`, `0` localhost refs).
- **Live Render Integration & Chrome UI Verification (`http://localhost:5173` preview → `https://smartflow-backend-ekt4.onrender.com` → `https://smartflow-ai-service-360k.onrender.com` → MySQL `8.4.13-13`)**:
  - **Dashboard Guide Demo Mode**: Sidebar `System connected`; Traffic Simulation `WORKING`; AI Model `PARTIALLY WORKING` (5-episode checkpoint loaded); Database Persistence `WORKING` (`MySQL 8.4.13-13`); Real-World Traffic Scenarios `WORKING`; Performance Comparison `WORKING`.
  - **Live Render SUMO Runs Persisted in MySQL**:
    - `#1`: Normal · DQN · 60s · `completed` · `0.06s` avg wait · `0` teleports/collisions
    - `#2`: Accident (`north_in_0`) · DQN · 120s · `completed` · `0.29s` wait · `87.75s` avg travel · `120.0 veh/hr` · `2` `traffic_metrics` rows · live DQN `Keep Phase` actions & rewards rendered
    - `#4`: Normal · Fixed-Time · 120s · `completed` · `0.38s` wait · `85.75s` avg travel · `240.0 veh/hr`
  - **`/api/experiments/compare?baselineId=1&aiId=2`**: Returned `avgWaitingTime`, `avgQueueLength`, `avgTravelTime`, `throughput`, `totalWaitingTime`.
  - **Browser Console / Page / HTTP Errors**: `0` errors during verified UI flow (`task-1057` & `task-1066`).

---

## 5. Manual Steps Required in Render Dashboard

1. Open [dashboard.render.com](https://dashboard.render.com) → select your **Static Site** (`smartflow-frontend-...`):
   - Copy its actual `.onrender.com` URL (note `https://smartflow-frontend.onrender.com` belongs to a different account/project; your Render service will have a generated suffix like `-xxxx`).
   - Under **Environment**, confirm `VITE_API_BASE_URL` = `https://smartflow-backend-ekt4.onrender.com` (or delete any stale override so [frontend/.env.production](../frontend/.env.production) is used automatically).
   - Click **Manual Deploy → Clear build cache & deploy** so your Render Static Site serves the latest build from `main`.
2. Verify `smartflow-backend-ekt4` and `smartflow-ai-service-360k` both show **Live** for the latest commit on `main`.
3. Wait ~30–60s on first visit after inactivity if Free services were sleeping, then demonstrate starting a `120s+` simulation from **Live Simulation** or **Traffic Scenarios**.

---

## 6. Remaining Limitations & Future Updates

- **Render Free Tier Cold Starts & Resources:** Free Web Services sleep after 15 minutes of inactivity (~30–60s wake time) and run on 512 MB RAM / 0.1 CPU. Avoid simultaneous heavy multi-episode DQN training in the cloud; keep demonstration simulations to `120s–300s` and train longer DQN models locally before pushing updated `checkpoints/*.pt` files.
- **Ephemeral Container Disk:** Runtime checkpoints created on Render reset on redeploy unless attached to paid persistent storage (experiments and metrics persist safely in your external MySQL 8 database).
- **Future Updates:** Commit and push to `main` (`git add . && git commit -m "..." && git push origin main`); with `autoDeploy: true`, Render rebuilds automatically.
