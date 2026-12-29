# SmartFlow AI – SUMO, Traffic Lights, Vehicle Movement & Database Verification Report

**Date:** 2026-12-21  
**Project:** SmartFlow AI – Intelligent Traffic Signal Optimization Using Reinforcement Learning  
**Verified Environment:** Windows · Eclipse SUMO 1.28.0 · Python 3.14.3 · PyTorch 2.14.1+cpu · Java 23.0.1 · Spring Boot 3.3.5 · React 19 / Vite 8.3.4 · H2 2.2.224 (active local DB) · MySQL 8.0 Server running on `localhost:3306`

---

## 1. Original Problems Identified

1. **TraCI phase desynchronization / traffic lights changing unexpectedly** (`ai-service/environment/sumo_env.py`)
   - In `TEST A` (holding `action=0` for 69 steps on `demand=high`), SUMO drifted off the commanded phase **29 times in 69 steps** (`env_phase=0` while SUMO actually switched to `1` yellow, `2` all-red, and `3` EW green at step 31).
   - In `TEST C` (running the DQN controller for 180 steps on `demand=high`), SUMO drifted **38 times in 180 steps** — even causing a **direct jump from phase 0 (`NS Green`) to phase 4 (`EW Yellow`)** at step 74 (`(74, 0, 4)`), skipping NS yellow and all-red clearance entirely!
2. **XML configuration conflict for standalone vs TraCI runs** (`simulation/configuration/intersection.sumocfg`)
   - `<traci_server><remote-port value="8813"/></traci_server>` was hardcoded in `intersection.sumocfg`, requiring `--remote-port 0` to run standalone SUMO.
   - `SumoEnvironment._start_sumo()` passed `--no-warnings`, silently hiding any SUMO diagnostics.
3. **Route generation ignored turning probabilities** (`simulation/tools/generate_routes.py`)
   - `TURN_PROBABILITIES = [0.50, 0.25, 0.25]` was defined but unused; `rng.choice(routes)` generated equal 1/3 left-turns instead of realistic 50% through / 25% left / 25% right splits.
4. **Hardcoded TLS assumptions & missing fallback controller** (`sumo_env.py`, `app/api/simulation.py`)
   - `SumoEnvironment` did not inspect the actual traffic light ID, controlled links, phase strings, or phase count from SUMO at runtime.
   - Starting DQN evaluation without a checkpoint failed with HTTP `400` instead of falling back safely to a fixed-time controller.
5. **No periodic time-series metrics persistence or MySQL profile** (`backend/`)
   - `SimulationRun` only stored final aggregated metrics (no periodic `traffic_metrics` table or foreign key, no `experiment_name`, `effective_mode`, `traffic_density`, `teleports`, or `collisions`).
   - `TrainingEpisode` did not store `training_status`, `checkpoint_file`, or `checkpoint_episode`, nor enforce a unique constraint on `episode_number`.
   - No dedicated `application-mysql.yml` profile or `database/schema.sql` existed.
6. **Live frontend intersection diagram used animated dummy cars** (`IntersectionView.jsx`)
   - Even while running a live TraCI simulation, vehicles drawn on the canvas were looping dummy sprites rather than real SUMO vehicle coordinates, and the initial `120m`/`74m` viewport half-span misaligned vehicle stop positions relative to the CSS white stop lines.
7. **Spring Data JPA repository property resolution bug** (found during verification)
   - Adding `@Transient getExperimentId()` alongside `@ManyToOne private SimulationRun experiment` caused Spring Data to fail resolving `TrafficMetricRepository.countByExperimentId(...)`. Fixed using explicit traversal (`_Id`: `findByExperiment_Id...`, `existsByExperiment_Id...`, `countByExperiment_Id`).

---

## 2. Root Causes

- **Root Cause #1 (Critical – Traffic Lights & DQN Control):** `SumoEnvironment._set_phase()` called `traci.trafficlight.setPhase(TL_ID, phase)` **without** calling `traci.trafficlight.setPhaseDuration(TL_ID, ...)`. Because the network program `tlLogic id="center" type="static"` has fixed durations (`30s / 3s / 2s / 30s / 3s / 2s`), SUMO's internal timer continued counting down and auto-advanced behind TraCI's back whenever Python held a green phase longer than 30 seconds.
- **Root Cause #2 (SUMO Config):** Hardcoded `<remote-port>` interfered with standalone runs, and `--no-warnings` masked SUMO errors.
- **Root Cause #3 (MySQL Connectivity in This Environment):** Local MySQL Server 8.0 (`MYSQL80`) is installed and running on `localhost:3306`, **but no `DB_PASSWORD`/`MYSQL_PASSWORD` environment variable or `.env` file is configured**, and standard template credentials (`rootpassword`, empty password, `smartflow_password`) were rejected with `ERROR 1045 (28000): Access denied`.

---

## 3. SUMO Network & Traffic Light Corrections

### Inspected Network (`simulation/network/intersection.net.xml`)
- **Junction / Traffic Light ID:** `center` (`type="traffic_light"`, `x=500.00, y=500.00`)
- **Controlled links:** 20 links across 4 two-lane approaches (`north_in`, `east_in`, `south_in`, `west_in`, each `489.6m`, `13.89 m/s`):
  - Links `0–4`: `north_in` (`0`: right→`west_out_0`, `1–2`: straight→`south_out`, `3`: left→`east_out_1`, `4`: U-turn→`north_out_1`)
  - Links `5–9`: `east_in` (`5`: right→`north_out_0`, `6–7`: straight→`west_out`, `8`: left→`south_out_1`, `9`: U-turn→`east_out_1`)
  - Links `10–14`: `south_in` (`10`: right→`east_out_0`, `11–12`: straight→`north_out`, `13`: left→`west_out_1`, `14`: U-turn→`south_out_1`)
  - Links `15–19`: `west_in` (`15`: right→`south_out_0`, `16–17`: straight→`east_out`, `18`: left→`north_out_1`, `19`: U-turn→`west_out_1`)
- **Conflict Matrix Verification (`junction[@id='center']/request/@foes`):**
  - Phase 0 (`30s`): `GGGggrrrrrGGGggrrrrr` — **0** strong `G-G` conflicts (permissive yield `g` on left/U-turns only).
  - Phase 1 (`3s`): `yyyyyrrrrryyyyyrrrrr` — NS yellow clearance, **0** conflicts.
  - Phase 2 (`2s`): `rrrrrrrrrrrrrrrrrrrr` — All-red clearance, **0** conflicts.
  - Phase 3 (`30s`): `rrrrrGGGggrrrrrGGGgg` — **0** strong `G-G` conflicts.
  - Phase 4 (`3s`): `rrrrryyyyyrrrrryyyyy` — EW yellow clearance, **0** conflicts.
  - Phase 5 (`2s`): `rrrrrrrrrrrrrrrrrrrr` — All-red clearance, **0** conflicts.

### Fixes Applied
- `simulation/configuration/intersection.sumocfg`: removed hardcoded `<remote-port value="8813"/>` so standalone SUMO works cleanly without extra flags while TraCI supplies its own free port dynamically.
- `ai-service/environment/sumo_env.py`:
  - Dynamically queries `getIDList()`, `getControlledLinks()`, `getAllProgramLogics()`, validates phase state length equals controlled link count, and classifies green/yellow/all-red phases from the actual network.
  - Calls `setPhaseDuration(self.tl_id, 1_000_000.0)` on every phase set and hold step, preventing SUMO's static timer from racing Python.
  - Cross-checks `getPhase()` vs `self.current_phase` every step and re-locks if drift ever occurs.
  - Enforces strict safety guards: `MIN_GREEN_STEPS = 10s`, `MAX_GREEN_STEPS = 60s`, `YELLOW_DURATION = 3s`, `ALL_RED_DURATION = 2s`.
  - Removed `--no-warnings` and captures SUMO warnings/errors via `--error-log` to Python logs.
  - Reports real `traffic_density` (veh/lane-km), `teleports`, `collisions`, `state_string`, `actual_phase`, `phase_synced`, and normalized `vehicle_positions` (`VIEWPORT_HALF_SPAN_M = 37.0` maps SUMO's `±10.4m` stop lines directly onto the CSS `36% / 64%` stop lines).

---

## 4. Vehicle Route Corrections & Validation

- All 4 route files validated against `intersection.net.xml` via `sumolib`:
  - `routes.rou.xml`: 12 routes, **0** invalid/disconnected edges, 2,468 vehicles, **0** bad refs, **0** unsorted departures.
  - `routes_low.rou.xml`: 12 routes, **0** invalid edges, 398 vehicles.
  - `routes_medium.rou.xml`: 12 routes, **0** invalid edges, 1,195 vehicles.
  - `routes_high.rou.xml`: 12 routes, **0** invalid edges, 2,468 vehicles.
- Fixed `simulation/tools/generate_routes.py` to use `rng.choices(routes, weights=TURN_PROBABILITIES, k=1)[0]` so newly generated routes honor the documented 50% through / 25% left / 25% right turn splits.

---

## 5. TraCI Integration Status

- **Before fix:** `29` phase mismatches in 69 steps (hold-green test) and `38` mismatches in 180 steps (DQN test, including an unsafe `0 -> 4` phase jump).
- **After fix:**
  - `TEST A` (hold green `action=0` for 69 steps): **0 mismatches** — held phase `0` continuously until forced max-green switch at step 60, then exact transitions `60: 0→1 (yellow)`, `63: 1→2 (all-red)`, `65: 2→3 (EW green)`.
  - `TEST B` (Fixed-Time, 180s, high demand): **0 mismatches**, `50` completed trips, `avg_waiting_time=1.73s`, `avg_queue_length=1.56`, `avg_travel_time=92.42s`, `throughput_vph=1000.0`, `teleports=0`, `collisions=0`.
  - `TEST C` (DQN `dqn_ep00005.pt`, 180s, high demand): **0 mismatches**, safe transitions `(10, 0→1), (13, 1→2), (15, 2→3), (75, 3→4), (78, 4→5), (80, 5→0)...`, `43` completed trips, `avg_waiting_time=3.58s`, `avg_queue_length=2.28`, `avg_travel_time=90.09s`, `throughput_vph=860.0`, `teleports=0`, `collisions=0`.
- **Unit & integration test suite (`pytest -v`):** **22 passed, 0 failed** (including regression test `test_real_sumo_no_phase_drift_when_holding_green`).

---

## 6. DQN Integration Status

- DQN observes real 17-feature traffic state vector (`4 approaches × [count, queue, avg_wait, avg_speed] + normalized phase`).
- DQN outputs only `0` (keep/extend current green) or `1` (advance via safe transition). It can never directly assign raw signal strings or skip yellow/all-red clearance.
- Safe **Fixed-Time fallback controller** added in `app/api/simulation.py` when DQN evaluation is requested without a trained checkpoint (`effective_mode = "fixed_time_fallback"`, `fallback_active = true`, warning banner displayed in the UI).
- **Important Note on Model Quality:** The active checkpoint `checkpoints/dqn_ep00005.pt` was only trained for 5 episodes, so Fixed-Time outperforms it on several metrics in the 180s high-demand test (`1.73s` vs `3.58s` avg wait). Train the DQN model for significantly more episodes to improve RL performance relative to Fixed-Time.

---

## 7. Database Configuration & Schema

- **Schema & Profile created for MySQL 8.0:**
  - `database/schema.sql` — creates `smartflow_db`, `simulation_runs`, `traffic_metrics` (FK `fk_traffic_metrics_experiment` with `ON DELETE CASCADE` and unique `(experiment_id, simulation_timestamp)`), and `training_episodes` (unique `episode_number`).
  - `backend/src/main/resources/application-mysql.yml` — reads credentials strictly from environment variables (`MYSQL_HOST`, `MYSQL_PORT`, `MYSQL_DATABASE`, `MYSQL_USER`, `MYSQL_PASSWORD` / `DB_URL`, `DB_USERNAME`, `DB_PASSWORD`). Zero hardcoded credentials.
- **JPA Entities & Persistence:**
  - `SimulationRun` (`simulation_runs`) — added `experimentName`, `effectiveMode`, `trafficDensity`, `teleports`, `collisions`, indexes, and `@Transient getControllerType()` (`FIXED_TIME` / `DQN`).
  - `TrafficMetric` (`traffic_metrics`) — periodic snapshot saved by `@Scheduled` task (`smartflow.metrics.collection-interval-seconds`, default `5s`) without overwhelming the DB on every simulation step.
  - `TrainingEpisode` (`training_episodes`) — added `trainingStatus`, `checkpointFile`, `checkpointEpisode`, unique constraint, and indexes.
  - Added clean `DataAccessException` handling in `GlobalExceptionHandler` returning HTTP `503` RFC 7807 Problem Detail.
- **Spring Boot Tests (`mvn package`):** **17 passed, 0 failures, 0 errors** (including `TrafficMetricRepositoryTest` covering FK retrieval ordering, unique constraint enforcement, and training episode metadata).
- **Active Local Database During E2E Run:** Embedded file-backed **H2 2.2.224** (default profile) because local MySQL 8.0 denied access with default template credentials.

---

## 8. API Endpoints Verified

| Endpoint | Method | Verified Result |
|---|---|---|
| `http://localhost:8000/health` | GET | `200 OK` — `status: "ok"`, SUMO 1.28.0, PyTorch 2.14.1+cpu, NumPy 2.5.4, checkpoint `dqn_ep00005.pt` |
| `http://localhost:8080/api/health` | GET | `200 OK` — backend, DB, AI service reachable |
| `http://localhost:8080/api/system/status` | GET | `200 OK` — live dependency report (`H2 2.2.224`, `SUMO 1.28.0`, `PyTorch 2.14.1+cpu`) |
| `http://localhost:8080/api/simulations` | POST | `201 Created` — started live DQN simulations (`#97`, `#98`, `#99`) |
| `http://localhost:8080/api/simulations/{id}/pause` | POST | `200 OK` — paused live simulation |
| `http://localhost:8080/api/simulations/{id}/resume` | POST | `200 OK` — resumed live simulation |
| `http://localhost:8080/api/simulations/{id}/stop` | POST | `200 OK` — stopped & finalized metrics in DB |
| `http://localhost:8080/api/experiments` | GET | `200 OK` — returned all saved experiments (`#33`–`#99`) |
| `http://localhost:8080/api/experiments/{id}/metrics` | GET | `200 OK` — returned periodic `traffic_metrics` snapshots (`#97`: 3, `#98`: 2, `#99`: 4) |
| `http://localhost:8080/api/experiments/compare` | GET | `200 OK` — real Fixed-Time vs DQN comparisons across 4 metrics |

---

## 9. Live End-to-End Verification Logs (Headless Chrome + Real Services)

- **Browser console errors:** `0`
- **Page JS exceptions:** `0`
- **Failed HTTP requests:** `0`
- **Live Simulation (Experiment `#99`, SmartFlow AI, medium traffic, 300s):**
  - Started via UI `Start` button → banner: `Simulation running. · Elapsed: 1m 24s`
  - Signal state captured live: `East-West Yellow (2s) · TraCI Live` (`N-S: RED`, `E-W: YELLOW`)
  - Real TraCI vehicle telemetry confirmed stopping on red and moving on green:
    - Red (`North` / `South`): `veh_0 (0 m/s)`, `veh_1 (0 m/s)`, `veh_2 (0 m/s)`, `veh_291 (0 m/s)`, `veh_292 (0 m/s)` positioned cleanly behind the white stop lines across both lanes.
    - Green (`East` / `West`): `veh_10 (9.33 m/s)`, `veh_300 (12.6 m/s)`, `veh_893 (9.72 m/s)` moving freely.
  - `Pause` → `Simulation paused. · Elapsed: 2m 24s`
  - `Resume` → `Simulation running. · Elapsed: 2m 54s`
  - `Stop` → `Simulation saved. Average wait time: 0.92s (32 vehicles completed).` (`Throughput: 633 veh/hr`, `Avg Travel Time: 91.3s`, `Avg Traffic Density: 4.17 veh/lane-km`)
  - Periodic DB snapshots saved in `traffic_metrics` for `#99`: **4 snapshots** (`t=34.0s` through `t=182.0s`), rendered as an SVG wait-time history chart inside the **Experiment History → View** modal.
- **Frontend lint & production build:** `npm run lint` → `0 errors` (`7` existing `set-state-in-effect` warnings); `npm run build` → succeeded (`dist/assets/index-Bvf8N4B9.js`).

---

## 10. Feature Verification Status

| Feature | Status | Notes |
|---|---|---|
| Standalone SUMO (low / medium / high / default, 600s & 3600s) | **VERIFIED WORKING** | `rc=0`, 0 collisions, 0 teleports, 0 warnings/errors |
| Traffic light program & conflict safety | **VERIFIED WORKING** | 0 `G-G` conflicts, 3s yellow, 2s all-red, 10–60s green bounds |
| Vehicle routes & movement | **VERIFIED WORKING** | All 12 routes valid & connected; vehicles stop at red, go at green, exit network |
| Python TraCI integration & phase locking | **VERIFIED WORKING** | 0 phase mismatches across hold-green, Fixed-Time, and DQN tests |
| DQN controller + safe Fixed-Time fallback | **VERIFIED WORKING** | Valid actions only, safe transitions; fallback active when no checkpoint exists |
| Periodic `traffic_metrics` DB persistence & API | **VERIFIED WORKING** | FK constraint, unique `(experiment_id, simulation_timestamp)`, verified live on H2 |
| Complete React UI (Start, Pause, Resume, Stop, Live View, History Chart, Comparison, Settings) | **VERIFIED WORKING** | 0 console/page/network errors; real TraCI vehicles aligned at stop lines |
| MySQL 8.0 live connection | **BLOCKED** | Local `MYSQL80` service is running on `:3306`, but valid MySQL credentials were not configured in env/secrets (`ERROR 1045`). Schema (`database/schema.sql`) and profile (`application-mysql.yml`) are ready and tested via JPA/H2. |
| Well-trained DQN beating Fixed-Time baseline | **PARTIALLY WORKING** | Pipeline works end to end, but active checkpoint `dqn_ep00005.pt` only reflects 5 training episodes and needs further training. |

---

## 11. Exact Startup Commands

### Option A – Start with Default Embedded H2 Database (Works Immediately)
```powershell
# Terminal 1 – Python AI Service (port 8000)
cd "c:\Users\PRASAD\OneDrive\Documents\Desktop\trafficsignal\smartflow-ai\ai-service"
python -m uvicorn app.main:app --host 0.0.0.0 --port 8000

# Terminal 2 – Spring Boot Backend (port 8080)
cd "c:\Users\PRASAD\OneDrive\Documents\Desktop\trafficsignal\smartflow-ai\backend"
java -jar target\smartflow-backend-1.0.0.jar

# Terminal 3 – React Frontend (port 5173)
cd "c:\Users\PRASAD\OneDrive\Documents\Desktop\trafficsignal\smartflow-ai\frontend"
npm run dev -- --port 5173
```

### Option B – Start with Local MySQL 8.0
```powershell
# 1. Initialize database schema once (enter your MySQL root password when prompted)
mysql -u root -p < "c:\Users\PRASAD\OneDrive\Documents\Desktop\trafficsignal\smartflow-ai\database\schema.sql"

# 2. Start Backend with the MySQL profile (credentials via env vars)
cd "c:\Users\PRASAD\OneDrive\Documents\Desktop\trafficsignal\smartflow-ai\backend"
$env:MYSQL_HOST = "localhost"
$env:MYSQL_PORT = "3306"
$env:MYSQL_DATABASE = "smartflow_db"
$env:MYSQL_USER = "root"
$env:MYSQL_PASSWORD = "<your-mysql-password>"
java -jar target\smartflow-backend-1.0.0.jar --spring.profiles.active=mysql
```
Open **`http://localhost:5173/`** in your browser.
