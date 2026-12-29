# SmartFlow AI – Pre-Deployment Project Audit

**Audit Date:** 2026-12-29  
**Workspace Root:** `smartflow-ai/`  
**Target Platform:** Render (Static Site + Docker Web Services) + GitHub + External Hosted MySQL  

---

## 1. Repository Layout & Entry Points

| Layer | Folder | Entry Point / Key Config | Tech Stack |
| --- | --- | --- | --- |
| Frontend | `frontend/` | `src/main.jsx` → `src/App.jsx`, `src/api/client.js`, `vite.config.js` | React 19.2.8, Vite 8.3.0, Lucide React 1.55.0 |
| Backend | `backend/` | `src/main/java/com/smartflow/backend/SmartFlowApplication.java`, `pom.xml`, `src/main/resources/application.yml`, `application-mysql.yml` | Java 23, Spring Boot 3.3.5, Spring Data JPA, Actuator, MySQL Connector/J, H2 |
| AI & SUMO Service | `ai-service/` | `app/main.py`, `app/api/{health,simulation,training}.py`, `environment/{sumo_env,scenario_manager,fixed_time}.py`, `agent/dqn_agent.py` | Python 3.11+ (tested on 3.14.3 local), FastAPI 0.133.0, PyTorch CPU `>=2.0`, SUMO + TraCI `>=1.19.0` |
| SUMO Simulation Assets | `simulation/` | `configuration/intersection.sumocfg`, `network/intersection.net.xml`, `routes/{routes,routes_low,routes_medium,routes_high,vehicle_types}.*` | Eclipse SUMO 1.28.0 four-way intersection (`center` TLS) |
| Model Checkpoints | `checkpoints/` | `checkpoint_meta.json`, `dqn_ep00001.pt`, `dqn_ep00002.pt`, `dqn_ep00005.pt`, `dqn_ep00500.pt` | PyTorch `.pt` state dicts |
| Database Schema | `database/` | `schema.sql` | MySQL 8.0 DDL (`simulation_runs`, `traffic_metrics`, `traffic_scenarios`, `scenario_incidents`, `training_episodes`) |

---

## 2. Local Baseline Verification Results (Pre-Edit)

All three application modules passed local verification prior to deployment changes:

1. **Python AI Service (`ai-service/`)**: `python -m pytest -q` → **30 passed in 38.77s** (covers FastAPI endpoints, DQN agent, Fixed-Time controller, TraCI phase/safety enforcement, and real SUMO runs across all 6 scenarios).
2. **Spring Boot Backend (`backend/`)**: `mvn test -q` → **exited with code 0** (`SmartFlowApplication` context, comparison calculation tests, and H2 JPA repository tests for `SimulationRun`, `TrafficMetric`, `TrafficScenario`, and `ScenarioIncident`).
3. **React Frontend (`frontend/`)**: `npm run build` → **built in 2.79s** (`dist/assets/index-GXUiDKdf.js`).
4. **Local MySQL 8.0**: Windows `MYSQL80` service is installed, but root authentication fails locally without user-supplied credentials (`ERROR 1045 (28000)`), so local Spring Boot runs default to embedded H2 file storage (`./data/smartflow_db`).

---

## 3. Feature Implementation Status (Honest Assessment)

| Feature | Current State | Evidence / Notes |
| --- | --- | --- |
| Dashboard Overview, Live Controls, 4-Way Intersection View | Implemented & working locally | Real TraCI telemetry (`vehicle_positions`, `signal_state`, per-approach queues/wait times). |
| 6 Traffic Scenarios (`normal`, `accident`, `heavy_rain`, `waterlogging`, `peak_hour`, `road_construction`) | Implemented & working locally | Verified via real SUMO execution and mid-run `activate`/`clear` REST endpoints. |
| DQN Signal Control & Training | Partially trained / working pipeline | Model loads & runs safely with yellow/all-red guards, but latest `checkpoint_meta.json` points to a 5-episode checkpoint (`dqn_ep00005.pt`), so performance does not yet beat Fixed-Time across all scenarios. |
| Performance Comparison & Experiment History | Implemented & working locally | Queries persisted DB runs and compares wait/queue/travel/throughput truthfully. |
| External Hosted MySQL Persistence | Ready in schema/JPA, not yet connected to live remote MySQL | Requires hosted MySQL URL + credentials via env vars (`SPRING_DATASOURCE_*`). |
| GitHub & Render Cloud Deployment | Missing / incomplete | No `.git` repo or root `.gitignore`, no `render.yaml`, Dockerfiles/env vars need Render adaptation. |

---

## 4. Deployment Gaps Identified (Required Changes Before Deploying)

### A. Version Control & Blueprint Gaps
1. **No Git repository or root `.gitignore`**: Workspace is not yet a Git repository; root `.gitignore` is needed so `.env`, `backend/data/`, `backend/target/`, `frontend/node_modules/`, `frontend/dist/`, `__pycache__/`, `.pytest_cache/`, and SUMO XML output logs are never committed.
2. **No `render.yaml` Blueprint**: Required to declare the Frontend Static Site, Backend Docker Web Service, and Python AI + SUMO service consistently without secrets.

### B. Frontend (`frontend/`) Gaps
1. **Environment Variable Naming & Fallback**: `src/api/client.js` checks `VITE_API_URL`, whereas `VITE_API_BASE_URL` is requested for Render (`VITE_API_BASE_URL=https://<backend>.onrender.com` or `.../api`). Both should be supported cleanly with safe `/api` path normalization.
2. **Direct `localhost:8000` Browser Calls in `SettingsPage.jsx`**: `api.getAiServiceHealth()` defaults to `http://localhost:8000`, which would trigger failed `localhost` requests from a public HTTPS website when the AI service runs privately on Render. AI service health checks in production must route through the Spring Boot `/api/system/status` proxy.
3. **Static Site Rewrite / Refresh**: Render Static Site needs a rewrite rule (`/* -> /index.html`) for client refresh resilience, plus correct `buildCommand` (`npm ci && npm run build` or `npm install && npm run build`) and `publishPath` (`dist`).

### C. Spring Boot Backend (`backend/`) Gaps
1. **Render Port & Interface Binding**: `application.yml` hardcodes `server.port: 8080`. Render provides dynamic `PORT`; backend must bind `0.0.0.0:${PORT:8080}`.
2. **Standard Environment Variables**: Support `SPRING_DATASOURCE_URL`, `SPRING_DATASOURCE_USERNAME`, `SPRING_DATASOURCE_PASSWORD` directly (alongside existing `DB_*` / `MYSQL_*`), `AI_SERVICE_URL` (supporting Render private hostport), and `CORS_ALLOWED_ORIGINS` (alongside `CORS_ORIGINS`).
3. **CORS Crash Prevention**: `WebConfig.java` uses `.allowedOrigins(...)` with `.allowCredentials(true)`, which throws if `*` is ever configured. Switching to `.allowedOriginPatterns(...)` safely supports exact URLs and wildcard Render subdomains (`https://*.onrender.com`).
4. **Startup / Health Check Resilience & Container Memory**:
   - `backend/Dockerfile` lacks JVM container memory flags (`-XX:MaxRAMPercentage=75.0`), which risks OOM on 512 MB Render containers.
   - `/api/health` returns `503` when DB is unreachable, while Actuator/liveness (`/api/health/live` or `/actuator/health/liveness`) should allow deployment verification and clear error diagnosis without crashing startup.
5. **External MySQL SSL Compatibility**: Hosted MySQL providers (Aiven, Railway, TiDB, etc.) frequently mandate TLS; `SPRING_DATASOURCE_URL` must pass through intact instead of forcing `useSSL=false`.

### D. Python AI & SUMO Service (`ai-service/`) Gaps
1. **Broken Docker Build Context**: `ai-service/Dockerfile` runs `COPY . .` inside `./ai-service`, omitting sibling `simulation/` (`.sumocfg`, `.net.xml`, `.rou.xml`) and `checkpoints/` (`*.pt`). On Render without Docker Compose bind mounts, SUMO crashes on missing `intersection.sumocfg`. Fix by setting `dockerContext: .` and `dockerfilePath: ai-service/Dockerfile`, copying `ai-service/`, `simulation/`, and `checkpoints/` to preserve exact relative layout.
2. **Hardcoded Windows Path in `checkpoints/checkpoint_meta.json`**: `"latest": "C:\\Users\\PRASAD\\...\\dqn_ep00005.pt"` fails on Linux Docker containers. `CheckpointManager` must resolve filenames relative to `MODEL_DIR`, and `checkpoint_meta.json` must store a portable relative filename (`dqn_ep00005.pt`).
3. **Render `$PORT` Binding**: `ai-service/Dockerfile` hardcodes `--port 8000` instead of `--port ${PORT:-8000}`.
4. **Headless Enforcement & Config Path Override**: On Linux/Render without X11 (`HEADLESS=true` or unset `DISPLAY`), `SumoEnvironment` must force `use_gui=False` instead of attempting `sumo-gui`, and honor optional `SUMO_CONFIG_PATH`.
5. **Checkpoint Persistence & Compute Limits on Render**: Render's container filesystem is ephemeral across deploys/restarts (unless a Persistent Disk is attached), and PyTorch + SUMO require substantial RAM/CPU (Free 512 MB tier is tight for multi-episode PyTorch training or high-demand SUMO runs; Starter/Standard tier or external object storage is recommended for training/checkpoint persistence).
6. **Public vs Private Networking**: On Render Free tier, Private Services are unavailable (paid plans only); `render.yaml` should document Private Service networking (`type: pserv`) for paid plans OR note fallback internal/authenticated Web Service routing depending on the Render plan selected.
