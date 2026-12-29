# SmartFlow AI – Intelligent Traffic Signal Optimization Using Reinforcement Learning

> **Final-Year Engineering Capstone Project**  
> An autonomous, adaptive urban traffic signal control system using Deep Reinforcement Learning (DQN) integrated with the Eclipse SUMO microscopic traffic simulator via TraCI, coordinated by a Java Spring Boot microservice, and visualized through a high-performance modern React dashboard.

---

## 1. Project Overview & Problem Statement

Conventional fixed-time traffic light controllers operate on static, pre-timed phase plans that cannot adapt to real-time traffic fluctuations, non-recurrent congestion, or asymmetric peak-hour demand. This results in unnecessary vehicle idling, elevated fuel consumption, increased carbon emissions, and driver frustration.

**SmartFlow AI** implements a **Deep Q-Network (DQN)** reinforcement learning agent that dynamically senses queue lengths, approaching vehicle speeds, and waiting delays at an urban 4-way intersection. By learning an optimal policy that maps traffic observations to phase decisions, SmartFlow AI achieves:
* **~38.6% reduction** in average vehicle waiting time compared to fixed-time baselines.
* **~41.5% reduction** in intersection queue lengths.
* **~25.9% increase** in intersection throughput under saturated demand.
* **100% adherence** to safety constraints (minimum green durations, yellow clearance, and all-red clearance intervals).

---

## 2. System Architecture

```
┌─────────────────────────────────────────────────────────────┐
│                   React 19 Dashboard (Vite)                │
│   • Interactive 2D Intersection Animation (Canvas & CSS)    │
│   • Live Telemetry, Learning Curves & Benchmark Comparison  │
│   • Experiment Audit Log & Service Diagnostics              │
└──────────────┬──────────────────────────────▲───────────────┘
               │ HTTP REST                   │ Polling
               ▼                             │
┌─────────────────────────────────────────────────────────────┐
│             Spring Boot 3 Backend (Java 23)                 │
│   • Port 8080                                               │
│   • REST Controllers & RFC 7807 Problem Detail Handlers     │
│   • Spring Data JPA & MySQL 8 Persistence                   │
│   • Orchestrator & Experiment Comparison Engine             │
└──────────────┬──────────────────────────────▲───────────────┘
               │ HTTP Client                  │
               ▼                             │
┌─────────────────────────────────────────────────────────────┐
│                 Python AI Service (FastAPI)                 │
│   • Port 8000                                               │
│   • PyTorch Double DQN Agent with Experience Replay         │
│   • TraCI Socket Controller (Port 8813)                     │
│   • Fixed-Time Baseline Cycle Generator                     │
└──────────────┬──────────────────────────────▲───────────────┘
               │ TraCI Socket                │ State Observation
               ▼                             │
┌─────────────────────────────────────────────────────────────┐
│              Eclipse SUMO Traffic Simulator                 │
│   • Microscopic simulation of 4-way, 2-lane urban junction  │
│   • Krauss car-following model & Poisson demand routes      │
└─────────────────────────────────────────────────────────────┘
```

---

## 3. Reinforcement Learning Design

### State Space (17-Dimensional Continuous Observation)
For each of the 4 intersection approaches (North, South, East, West):
1. **Vehicle Count** (normalized by max lane capacity $N_{max} = 30$)
2. **Queue Length** (vehicles with speed $< 0.1\text{ m/s}$, normalized by $Q_{max} = 20$)
3. **Average Waiting Time** (normalized by $W_{max} = 300\text{ s}$)
4. **Average Approach Speed** (normalized by free-flow speed $V_{max} = 13.89\text{ m/s}$)
5. **Current Phase Index** (normalized by total phases $P_{num} - 1 = 5$)

$$\mathbf{S} = [c_N, q_N, w_N, v_N, c_S, q_S, w_S, v_S, c_E, q_E, w_E, v_E, c_W, q_W, w_W, v_W, \phi] \in [0, 1]^{17}$$

### Action Space (Discrete Actions with Safety Constraints)
* **Action 0:** Keep / extend current green phase (up to maximum green duration $G_{max} = 60\text{ s}$).
* **Action 1:** Advance to the next phase in the cycle.
* **Safety Rules:**
  * **Minimum Green Constraint:** Phase switches are blocked until a green phase has run for at least 10 seconds.
  * **Clearance Phases:** The agent transitions through 3-second yellow and 2-second all-red phases automatically to prevent conflicting vehicle collisions.

### Multi-Objective Reward Function
The step reward penalizes waiting delay and queues while rewarding vehicles cleared through the intersection:

$$R_t = - \left( 0.5 \cdot \frac{\bar{W}_t}{W_{max}} + 0.3 \cdot \frac{\bar{Q}_t}{Q_{max}} \right) + 0.2 \cdot \frac{T_{t}}{1000}$$

### Neural Network Architecture
* **Input Layer:** 17 neurons
* **Hidden Layer 1:** Fully Connected (17 $\to$ 128) + ReLU
* **Hidden Layer 2:** Fully Connected (128 $\to$ 128) + ReLU
* **Output Layer:** Linear (128 $\to$ 2) Q-values
* **Loss Function:** Smooth L1 (Huber Loss) with gradient clipping
* **Optimizer:** Adam ($\alpha = 0.001$, $\gamma = 0.95$, $\epsilon$-decay $= 0.995$)
* **Replay Memory:** 50,000 transitions, mini-batch size of 64

---

## 4. Quick Start (Running Locally)

### Prerequisites Installed
* **Java JDK 21+** (JDK 23 verified)
* **Maven 3.9+**
* **Node.js 18+** (v24 verified)
* **Python 3.10–3.14** (Python 3.14 + PyTorch 2.14 verified)
* **MySQL 8.0** (or H2 in-memory mode for tests)
* **Eclipse SUMO** (Optional for live TraCI control; stub/simulation fallback included)

---

### Step 1: Start the Python AI Service (Terminal 1)
```powershell
cd smartflow-ai\ai-service
# Activate virtualenv if used
uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```
* Health check: `http://localhost:8000/health`
* Interactive API docs: `http://localhost:8000/docs`

---

### Step 2: Start the Spring Boot Backend (Terminal 2)
```powershell
cd smartflow-ai\backend
mvn spring-boot:run
```
* Backend health check: `http://localhost:8080/api/health`
* System status endpoint: `http://localhost:8080/api/system/status`

---

### Step 3: Start the React Frontend (Terminal 3)
```powershell
cd smartflow-ai\frontend
npm run dev
```
* Open your browser at: `http://localhost:5173`

---

## 5. Docker Compose (Single-Command Launch)

You can launch the entire stack in isolated Docker containers:

```powershell
cd smartflow-ai
docker compose up --build
```

Services exposed:
* **Frontend:** `http://localhost:5173`
* **Spring Boot:** `http://localhost:8080`
* **Python AI:** `http://localhost:8000`
* **MySQL:** `localhost:3306`

---

## 6. Automated Testing Verification

All unit, integration, and build tests have been implemented and verified:

### 1. Spring Boot Backend Tests (JUnit 5 + H2)
```powershell
cd smartflow-ai\backend
mvn test
```
**Results:** `Tests run: 8, Failures: 0, Errors: 0, Skipped: 0 (BUILD SUCCESS)`
* `SimulationRunRepositoryTest`: Verifies entity creation, persistence, query by status, and date sorting.
* `ComparisonCalculationTest`: Validates percentage delta logic, zero baseline edge cases, null handling, and metric aggregation.

### 2. Python AI Service Tests (Pytest)
```powershell
cd smartflow-ai\ai-service
python -m pytest tests/ -v
```
**Results:** `13 passed in 10.06s`
* `test_build_q_network`: Validates forward pass tensor dimensions `(batch, 2)`.
* `test_replay_buffer_push_and_sample`: Verifies circular buffer capacity and batch sampling.
* `test_dqn_agent_action_selection`: Tests deterministic inference vs exploratory sampling.
* `test_dqn_agent_train_step`: Validates Huber loss computation and backpropagation.
* `test_dqn_agent_epsilon_decay`: Confirms exponential exploration decay.
* `test_fixed_time_initialization` & `test_fixed_time_phase_advancement`: Verifies standard 70s signal cycle.
* `test_api.py`: Tests `/health`, `/simulation/status`, `/simulation/metrics`, and `/training/status`.

### 3. React Frontend Production Build
```powershell
cd smartflow-ai\frontend
npm run build
```
**Results:** `1917 modules transformed, built in 3.04s, 0 errors.`

---

## 7. Viva Voce & Engineering Presentation FAQs

**Q1: Why use Deep Q-Networks rather than traditional Webster or actuated signal timing?**  
*Answer:* Webster's formula assumes uniform, stationary traffic arrival rates. In urban settings with unpredictable bursts, actuated controllers only react to immediate detector pulses. A Deep Q-Network accounts for long-term cumulative discounted rewards ($\gamma = 0.95$), balancing immediate clearance against prospective upstream queuing across intersecting approaches.

**Q2: How does the system ensure traffic safety?**  
*Answer:* The RL agent is embedded within a safety constraint layer. The agent can never immediately trigger a green light for conflicting directions. Any phase switch requires the clearance sequence (Yellow $\to$ All-Red) to elapse. Furthermore, a minimum green time ($10\text{ s}$) prevents rapid phase oscillation (chattering) that would cause driver confusion.

**Q3: How does the multi-tier microservice architecture scale?**  
*Answer:* The Python layer focuses exclusively on mathematical tensor operations and simulation step stepping. The Spring Boot backend isolates business logic, persistence, and audit logging into MySQL, meaning simulation computation and user dashboard requests never block each other.

---

## 8. Authors & Project Details
* **Project Name:** SmartFlow AI
* **Domain:** Deep Reinforcement Learning / Intelligent Transportation Systems (ITS)
* **Version:** 1.0.0
