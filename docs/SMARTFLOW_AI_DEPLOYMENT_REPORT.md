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
| **React + Vite Frontend** (`smartflow-frontend`, Render Static Site) | **VERIFIED WORKING (LIVE ON RENDER)** | `https://smartflow-frontend-lrel.onrender.com` | Verified live in headless Chrome (`task-1110` & `task-1119`): Dashboard Guide Demo Mode `System connected`, SPA rewrite (`/* -> /index.html`), 6 Traffic Scenarios, Live Simulation Peak-Hour DQN run (`#6`, `450 veh/hr`), 4 Comparison charts, 6 Experiment History rows from MySQL `8.4.13-13`, Settings connectivity, `0` console/page/HTTP errors. |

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

5. **JVM Memory Guard for Render Free (512 MB RAM)**
   - *Cause:* `-XX:MaxRAMPercentage=75.0` allowed JVM heap + metaspace + thread stacks to approach Render Free's 512 MB container cap during polling spikes, causing occasional `502` container restarts.
   - *Fix:* Capped JVM heap/metaspace/stack in `backend/Dockerfile` (`-Xms96m -Xmx220m -XX:MaxMetaspaceSize=96m -Xss256k`) and relaxed UI polling intervals (`8s` background / `2s` active) in `App.jsx` and `LiveSimulationPage.jsx` (commit `fd03fd1`).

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
  - **Live Public Website End-to-End Verification (`https://smartflow-frontend-lrel.onrender.com/` on commit `fd03fd1`)**:
  - **All 7 Pages Verified**: Dashboard Guide Demo Mode (`System connected`), SPA refresh rewrite (`/dashboard`), Live Simulation (ran `#6 Peak-Hour` DQN for `120s`, saved `450 veh/hr` and live `Advance Phase` rewards to MySQL), Traffic Scenarios (`6` cards), AI Model (`Available · 5 episodes`), Performance Comparison (`4` live Recharts bar charts comparing `#4 Fixed-Time` vs `#5 SmartFlow AI`), Experiment History (`6` MySQL rows), and Settings (`MySQL 8.4.13-13`, `SUMO 1.18.0`).
  - **Browser Console / Page / HTTP Errors (`task-1119`)**: `0` console errors, `0` page errors, `0` HTTP errors.

---

## 5. How to Run a Live Simulation on the Public Website

1. Open **`https://smartflow-frontend-lrel.onrender.com/`** in your browser *(allow ~30–50 seconds on the very first load if Render Free services were asleep after 15 minutes of inactivity)*.
2. Confirm the bottom-left status says **`System connected`** and **Project Demonstration Overview** shows live status badges.
3. Click **Live Simulation** (or **Traffic Scenarios**), choose a scenario (e.g., `Peak-Hour Traffic` or `Accident Situation`), set Controller to `SmartFlow AI`, and click **Start**.
4. Watch vehicles move, traffic signal lights cycle safely, and **Recent Signal Decisions (DQN / Controller)** update live.
5. Wait for completion (or click **Stop**), then open **Experiment History** and **Performance Comparison** to show your college guide real saved results from MySQL.

---

## 6. Remaining Limitations & Future Updates

- **Render Free Tier Cold Starts & Resources:** Free Web Services sleep after 15 minutes of inactivity (~30–60s wake time) and run on 512 MB RAM / 0.1 CPU. Avoid simultaneous heavy multi-episode DQN training in the cloud; keep demonstration simulations to `120s–300s` and train longer DQN models locally before pushing updated `checkpoints/*.pt` files.
- **Ephemeral Container Disk:** Runtime checkpoints created on Render reset on redeploy unless attached to paid persistent storage (experiments and metrics persist safely in your external MySQL 8 database).
- **Future Updates:** Commit and push to `main` (`git add . && git commit -m "..." && git push origin main`); with `autoDeploy: true`, Render rebuilds automatically.
