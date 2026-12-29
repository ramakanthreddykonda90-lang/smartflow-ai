# SmartFlow AI – Real-World Traffic Scenarios Integration & Verification Report

## Summary Status Overview

| Component / Feature | Status | Notes |
| --- | --- | --- |
| 6 SUMO / TraCI Traffic Scenarios (`normal`, `accident`, `heavy_rain`, `waterlogging`, `peak_hour`, `road_construction`) | **VERIFIED WORKING** | Tested individually in `pytest` against live SUMO 1.28.0 and end-to-end through the React/Spring Boot/FastAPI stack with `0` teleports and `0` collisions. |
| Mid-Simulation Incident Activation & Clearance / Road Restoration | **VERIFIED WORKING** | Tested live via `TrafficScenariosPage` and `/api/simulations/{id}/incident/activate` + `/clear` (`Capacity: 45%` restored to `100%`, lane speeds restored to `13.89 m/s`). |
| DQN & Fixed-Time Signal Control Across Scenarios | **VERIFIED WORKING** | Same trained DQN policy (`checkpoints/checkpoint_meta.json`, 5 episodes) and Fixed-Time fallback run safely through the shared TraCI phase-lock and yellow/all-red state machine across all scenarios. |
| Frontend `Traffic Scenarios`, `Performance Comparison` Presets, & `Experiment History` | **VERIFIED WORKING** | `npm run lint` (`0` errors), `npm run build` (`vite v8.3.4`), and headless Chrome E2E verification across all pages and 6 comparison presets (`0` console/page/HTTP errors, `0` horizontal overflow). |
| Persistence via Spring Boot JPA / Embedded H2 (`smartflow_db`) | **VERIFIED WORKING** | 29 experiments, 18 `traffic_scenarios` rows, 12 `scenario_incidents` rows, and periodic `traffic_metrics` rows persisted and queried cleanly (`mvn test`: 18/18 passing). |
| Live MySQL 8.0 Server Connection (`MYSQL80` on `localhost:3306`) | **BLOCKED** | Schema (`database/schema.sql`) and `application-mysql.yml` profile are updated and ready, but local `MYSQL80` authentication fails with `ERROR 1045 (28000): Access denied` because the database password env var (`MYSQL_PASSWORD` / `DB_PASSWORD`) is not set in this environment. |

---

## 1. Implemented Traffic Scenarios

All six real-world scenarios are integrated into `ai-service/environment/scenario_manager.py`, Spring Boot (`backend/`), and the React frontend (`TrafficScenariosPage.jsx`):

1. **Normal Traffic (`normal`)**
   - Clear driving conditions, standard lane speed (`13.89 m/s`), full road capacity (`100%`), regular car-following behavior (`tau=1.0`, `decel=4.5`).
2. **Accident Situation (`accident`)**
   - Places a stationary obstruction vehicle (`__accident_*`) via TraCI `vehicle.add()` + `setStop()` upstream of the intersection (`lane_len - 130m`) on the chosen approach lane (`north_in_0`, `south_in_0`, `east_in_0`, `west_in_0`) and applies severity-scaled speed caps on the blocked and adjacent lanes.
   - Supports incident activation (`POST .../incident/activate`) and clearance/road restoration (`POST .../incident/clear`) mid-simulation.
3. **Heavy Rain (`heavy_rain`)**
   - Network-wide weather effect reducing incoming/outgoing lane `setMaxSpeed()` and increasing vehicle headway (`setTau`) and reducing braking deceleration (`setDecel`) across active and newly departed vehicles.
   - Clearing restores `DEFAULT_TAU`, `DEFAULT_DECEL`, and normal `13.89 m/s` lane speeds.
4. **Waterlogging / Flooding (`waterlogging`)**
   - Supports both `partial_closure` (single-lane flooding barrier `__water_*` + approach crawl speed) and full approach speed/capacity reduction, calling `traci.vehicle.rerouteTraveltime()` for approaching vehicles where alternate valid lanes exist.
   - Supports flood clearance restoring normal lane speed and capacity.
5. **Peak-Hour Traffic (`peak_hour`)**
   - Generates a temporary asymmetric `.rou.xml` file (`generate_peak_hour_route_file`) with severity-scaled elevated directional demand (`north ~720`, `south ~620`, `east ~300`, `west ~260` base flows) cleaned up automatically in `SumoEnv.close()`.
6. **Road Construction / Lane Closure (`road_construction`)**
   - Places a work-zone barrier (`__workzone_*`) on the selected target lane and lowers adjacent lane speed, simulating tapered merge capacity loss until completed/reopened via `clear_incident()`.

---

## 2. SUMO & TraCI Changes

- **`ai-service/environment/scenario_manager.py`**
  - Added `ScenarioConfig`, `SCENARIO_METADATA`, `generate_peak_hour_route_file()`, and `ScenarioManager` (`apply_tick()`, `activate_incident()`, `clear_incident()`, `status()`).
  - **Root-cause fix for right-turn lane closures:** Calling `traci.lane.setDisallowed()` directly on `*_in_0` crashed SUMO with `Vehicle 'veh_2' has no valid route` because exclusive right-turn links in the intersection network only exit `*_in_0`. Modeling lane blockages with an upstream stationary obstacle (`__accident_*` / `__workzone_*` / `__water_*`) at `lane_len - 130m` forces realistic merging before the intersection while leaving downstream turn connections intact.
  - Obstacles are removed cleanly using `conn.vehicle.remove(obs_id, reason=3)` (`REMOVE_ARRIVED`) so SUMO does not emit `skips stop` warnings.
- **`ai-service/environment/sumo_env.py`**
  - Integrated `ScenarioConfig` and `ScenarioManager` into `reset()`, `step()`, `get_traffic_state()`, `activate_incident()`, `clear_incident()`, and `close()`.
  - Filtered synthetic obstacle vehicle IDs (`startswith("__")`) out of active vehicle counts, arrivals, waiting times, and throughput calculations so metrics reflect real traffic only.
  - Exported `available_capacity_ratio`, `scenario`, `scenario_type`, and `scenario_status` in simulation snapshots and final summaries.
  - Preserved phase-lock behavior (`setPhaseDuration(..., 1_000_000.0)`) and viewport geometry (`VIEWPORT_HALF_SPAN_M = 37.0`).

---

## 3. DQN Integration

- No separate hardcoded signal timings are used per scenario; both `dqn` and `fixed_time` controllers operate through the same `SumoEnv` step loop using real TraCI observations (per-approach vehicle counts, queue lengths, waiting times, active signal phase, traffic density, and scenario capacity state).
- Every controller decision respects `MIN_GREEN`, `MAX_GREEN`, mandatory yellow (`3s`), and all-red (`1s`) clearance transitions; conflicting movements never receive green simultaneously.
- Because the loaded model checkpoint (`checkpoints/checkpoint_meta.json`, pointing to `dqn_ep00005.pt`) only has 5 training episodes, the UI and backend report actual measured comparison outcomes without claiming universal DQN superiority.

---

## 4. Database Changes (JPA & MySQL Schema)

- **`database/schema.sql`**: Added `traffic_scenarios` and `scenario_incidents` tables (with `experiment_id` foreign keys to `simulation_runs` and indexes on `(scenario_type, start_time)` / `(incident_type, incident_status)`), plus `scenario_type`, `severity`, `affected_target`, `incident_status`, `scenario_config` on `simulation_runs` and `controller_type`, `scenario_type` on `traffic_metrics`.
- **`backend/src/main/resources/application-mysql.yml`**: Reads `MYSQL_HOST`, `MYSQL_PORT`, `MYSQL_DATABASE`, `MYSQL_USER`, and `MYSQL_PASSWORD` (no hardcoded passwords).
- **Entities & Repositories (`backend/src/main/java/com/smartflow/backend/`)**:
  - Created `TrafficScenario.java`, `ScenarioIncident.java`, `TrafficScenarioRepository.java`, `ScenarioIncidentRepository.java`.
  - Updated `SimulationRun.java`, `TrafficMetric.java`, `StartSimulationRequest.java`, `SimulationService.java`, `SimulationController.java`, and `DashboardController.java` so scenario configurations, incident transitions (`active`/`cleared`), and periodic traffic metrics are saved transactionally per experiment.
- **Runtime Database Status**:
  - Active runtime uses the Spring Boot default embedded H2 database (`backend/data/smartflow_db`), where all scenario and incident CRUD operations were verified live (`29` experiments, `18` `traffic_scenarios` records, `12` `scenario_incidents` records).
  - Live MySQL (`MYSQL80`) remains **BLOCKED** by local authentication (`ERROR 1045 (28000)`) until valid credentials are supplied via `MYSQL_PASSWORD` and `--spring.profiles.active=mysql`.

---

## 5. API Endpoints

### FastAPI AI Service (`http://localhost:8000`)
- `GET /simulation/scenarios` — Lists all 6 scenario definitions (`scenario_type`, `name`, description, defaults).
- `POST /simulation/start` — Starts SUMO with scenario parameters (`scenario_type`, `affected_target`, `severity`, `incident_start_s`, `incident_duration_s`, `partial_closure`).
- `POST /simulation/scenario/activate` — Activates or updates the incident in the active SUMO run.
- `POST /simulation/scenario/clear` — Clears the active incident and restores normal road speed/capacity.

### Spring Boot Backend (`http://localhost:8080`)
- `GET /api/scenarios` — Proxies the scenario catalog.
- `GET /api/scenarios/history` — Lists persisted `TrafficScenario` records.
- `GET /api/incidents` — Lists persisted `ScenarioIncident` records.
- `GET /api/experiments/{id}/incidents` — Returns incidents recorded for a specific experiment.
- `POST /api/simulations/{id}/incident/activate` — Activates incident in AI service and records/updates DB incident state.
- `POST /api/simulations/{id}/incident/clear` — Clears incident in AI service and updates DB incident/experiment state.

---

## 6. Frontend Updates

- **`TrafficScenariosPage.jsx`**: Beginner-friendly 6-card scenario selector, sensible defaults (`medium`, `180s` minimum/recommended for full trip completion), Start/Pause/Resume/Stop/Reset controls, mid-run `Activate Incident` / `Clear & Restore Road` buttons, live status banners, and intersection view.
- **`IntersectionView.jsx`**: Displays live corner condition badges (`ACCIDENT`, `FLOODED`, `WORK ZONE`, `RAIN`) and affected-lane hazard bars when an incident is active.
- **`ComparisonPage.jsx`**: Adds 6 quick comparison presets (`Fixed-Time vs DQN`, `Normal vs Accident`, `Normal vs Heavy Rain`, `Normal vs Waterlogging`, `Normal vs Peak-Hour`, `Normal vs Construction`) preferring completed equal-duration (`>= 180s`), matching-demand pairs with honest plain-English summaries.
- **`ExperimentHistoryPage.jsx`**: Displays a `Scenario` badge column and includes `Recorded Incident Details` inside each experiment modal.

---

## 7. Automated & End-to-End Test Results

### Automated Suites (Run after final code edits)
- **Python (`ai-service/`)**: `python -m pytest -v` → **30 passed in 34.34s** (`test_api.py`, `test_dqn_agent.py`, `test_fixed_time.py`, `test_scenarios.py`, `test_sumo_and_safety.py`, including parametrized real SUMO runs for all 6 scenarios).
- **Spring Boot (`backend/`)**: `mvn test` → **Tests run: 18, Failures: 0, Errors: 0, Skipped: 0** (`BUILD SUCCESS`), including `TrafficScenarioRepositoryTest`, `TrafficMetricRepositoryTest`, `SimulationRunRepositoryTest`, `SimulationServiceTest`, and `ComparisonCalculationTest`.
- **Frontend (`frontend/`)**:
  - `npm run lint` → **0 errors** (9 pre-existing `react(set-state-in-effect)` warnings).
  - `npm run build` → **Success** (`dist/assets/index-GXUiDKdf.js`, built in `1.60s`).

### Live 180-Second Full-Stack Simulation Runs (SUMO 1.28.0 + FastAPI + Spring Boot + H2)

| Exp ID | Scenario | Controller | Demand | Duration | Status | Avg Wait (s) | Avg Queue (veh) | Avg Travel (s) | Throughput (veh/hr) | Density | Teleports / Collisions |
| --- | --- | --- | --- | --- | --- | ---: | ---: | ---: | ---: | ---: | --- |
| `#137` | `normal` | `dqn` | `medium` | `180s` | `completed` | 0.75 | 0.51 | 89.50 | 640.0 | 4.19 | 0 / 0 |
| `#145` | `normal` | `fixed_time` | `medium` | `180s` | `completed` | 1.21 | 0.65 | 87.68 | 500.0 | 4.32 | 0 / 0 |
| `#138` | `accident` | `fixed_time` | `medium` | `180s` | `completed` | 0.92 | 0.57 | 87.40 | 400.0 | 5.17 | 0 / 0 |
| `#146` | `accident` | `dqn` | `medium` | `180s` | `completed` | 2.25 | 1.04 | 89.53 | 340.0 | 5.71 | 0 / 0 |
| `#139` | `heavy_rain` | `dqn` | `medium` | `180s` | `completed` | 1.06 | 0.56 | 143.00 | 120.0 | 6.31 | 0 / 0 |
| `#140` | `waterlogging` | `dqn` | `medium` | `180s` | `completed` | 0.87 | 0.54 | 92.91 | 440.0 | 5.42 | 0 / 0 |
| `#141` | `peak_hour` | `dqn` | `medium` | `180s` | `completed` | 1.15 | 0.85 | 90.33 | 1040.0 | 6.86 | 0 / 0 |
| `#142` | `road_construction` | `dqn` | `medium` | `180s` | `completed` | 1.03 | 0.51 | 88.46 | 520.0 | 4.67 | 0 / 0 |

### Headless Chrome E2E Verification (`Traffic Scenarios`, `Performance Comparison`, `Experiment History`)
- All 6 scenario cards rendered (`6/6`), `0` horizontal overflow.
- All 6 comparison presets (`Fixed-Time vs DQN`, `Normal vs Accident`, `Normal vs Heavy Rain`, `Normal vs Waterlogging`, `Normal vs Peak-Hour`, `Normal vs Construction`) rendered 4 Recharts bar charts each with matching `180s` `medium`-demand completed runs and **zero** mismatch warnings (`hasWarning: false`, `hasNotice: false`).
- Experiment `#146` verified 5 saved periodic `traffic_metrics` rows tagged `controllerType: "DQN"`, `scenarioType: "accident"`.
- **0 console errors**, **0 uncaught page errors**, **0 HTTP >= 400 failed requests**.

---

## 8. Remaining Limitations

1. **MySQL Runtime Authentication (`BLOCKED`):** Local Windows `MYSQL80` denies root login (`ERROR 1045`). Supplying valid credentials via environment variables (`MYSQL_USER`, `MYSQL_PASSWORD`) and launching Spring Boot with `--spring.profiles.active=mysql` is required to switch persistence from H2 to MySQL 8.0.
2. **DQN Training Depth:** The current checkpoint (`dqn_ep00005.pt`) is only trained for 5 episodes, so its decisions do not yet outperform Fixed-Time consistently under severe lane blockages (e.g., `#146` Accident DQN vs `#138` Accident Fixed-Time). Further training across multi-scenario demand profiles on the AI Model page is recommended.
3. **Single-Intersection Topology:** Alternative-route diversions in this single 4-way intersection network represent lane-level merging and travel-time rerouting along incoming approaches rather than city-wide multi-intersection detours.

---

## 9. Exact Commands to Start the Complete Project

1. **Optional – Enable MySQL 8.0 schema and profile:**
   ```powershell
   $env:MYSQL_HOST = "localhost"
   $env:MYSQL_PORT = "3306"
   $env:MYSQL_DATABASE = "smartflow_db"
   $env:MYSQL_USER = "root"
   $env:MYSQL_PASSWORD = "<your-mysql-password>"
   # Apply database\schema.sql to smartflow_db, then start backend with:
   # java -jar target\smartflow-backend-1.0.0.jar --spring.profiles.active=mysql
   ```
2. **Start Python FastAPI AI + SUMO Service (Terminal 1):**
   ```powershell
   cd c:\Users\PRASAD\OneDrive\Documents\Desktop\trafficsignal\smartflow-ai\ai-service
   python -m uvicorn app.main:app --host 0.0.0.0 --port 8000
   ```
3. **Start Java Spring Boot Backend (Terminal 2, default H2 profile):**
   ```powershell
   cd c:\Users\PRASAD\OneDrive\Documents\Desktop\trafficsignal\smartflow-ai\backend
   java -jar target\smartflow-backend-1.0.0.jar
   ```
4. **Start React Frontend (Terminal 3):**
   ```powershell
   cd c:\Users\PRASAD\OneDrive\Documents\Desktop\trafficsignal\smartflow-ai\frontend
   npm run dev -- --port 5173
   ```
5. **Open Application:** Navigate to `http://localhost:5173`.
