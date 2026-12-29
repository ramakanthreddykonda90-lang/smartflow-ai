"""
sumo_env.py
===========
SUMO traffic simulation environment using TraCI.

Key design guarantees:
  1. Dynamically inspects the actual SUMO network and traffic light program
     (TL ID, controlled links, incoming approach edges, phase strings, lengths).
  2. Calls `setPhaseDuration(..., 1_000_000.0)` on every phase assignment so
     SUMO's static timer never auto-advances behind TraCI's back.
  3. Cross-checks actual TraCI phase against internal phase every step and
     enforces strict safe transitions (green -> yellow -> all-red -> next green).
  4. Never suppresses SUMO warnings silently; logs any warnings from error-log.
  5. Exposes live metrics, traffic density, teleport/collision counts, and
     normalized vehicle positions near the intersection.

State Vector (17 features total):
    For each of 4 approaches (north, south, east, west):
        [0] vehicle_count     - normalized by MAX_VEHICLES_PER_LANE
        [1] queue_length      - normalized by MAX_QUEUE_LENGTH
        [2] avg_waiting_time  - normalized by MAX_WAIT_TIME
        [3] avg_speed         - normalized by MAX_SPEED
    [16] current_phase_norm   - phase index / (num_phases - 1)

Action Space (2 discrete actions):
    0: Keep/extend current green phase (up to MAX_GREEN_STEPS)
    1: Advance to next phase (enforces MIN_GREEN_STEPS, then yellow -> all-red -> green)
"""

import logging
import os
import subprocess
import tempfile
import time
from pathlib import Path
from typing import Optional

import numpy as np

from environment.scenario_manager import (
    ScenarioConfig,
    ScenarioManager,
    generate_peak_hour_route_file,
)

logger = logging.getLogger(__name__)

# ─── Constants ────────────────────────────────────────────────────────────────
MAX_VEHICLES_PER_LANE = 30.0
MAX_QUEUE_LENGTH = 20.0
MAX_WAIT_TIME = 300.0        # seconds
MAX_SPEED = 13.89            # m/s (50 km/h)
NUM_PHASES = 6               # Default 6-phase plan for center junction

STATE_SIZE = 17              # 4 approaches × 4 features + 1 phase feature
ACTION_SIZE = 2              # Keep current phase / Advance to next phase

# Safety timing invariants (simulation steps = seconds)
MIN_GREEN_STEPS = 10
MAX_GREEN_STEPS = 60
YELLOW_DURATION = 3
ALL_RED_DURATION = 2

# Default approach -> incoming edge mapping (validated/overridden from network)
APPROACH_EDGES = {
    "north": "north_in",
    "south": "south_in",
    "east":  "east_in",
    "west":  "west_in",
}

# Default phase classifications (validated/updated from actual program logic)
GREEN_PHASES = {0, 3}
YELLOW_PHASES = {1, 4}
ALL_RED_PHASES = {2, 5}

PHASE_NAMES = {
    0: "North-South Green",
    1: "North-South Yellow",
    2: "All Red",
    3: "East-West Green",
    4: "East-West Yellow",
    5: "All Red",
}

# Default TraCI junction ID (dynamically verified against the SUMO network)
TL_ID = "center"

# Lock TraCI's active phase duration so SUMO's static timer never races Python
TRACI_HOLD_DURATION_S = 1_000_000.0

# Viewport half-span around junction center for live frontend vehicle rendering.
# Because top/left % spans 2 * span, 37.0m maps SUMO's ±10.4m stop lines directly
# to the CSS 36% / 64% white stop lines (50 ± (10.4 / 74) * 100 = 35.95% / 64.05%).
VIEWPORT_HALF_SPAN_M = 37.0
MAX_REPORTED_VEHICLES = 60


def _classify_phase_state(state: str) -> str:
    """Classify a SUMO red/yellow/green phase state string."""
    if not state:
        return "unknown"
    if any(ch in ("G", "g") for ch in state):
        return "green"
    if any(ch in ("y", "Y") for ch in state):
        return "yellow"
    if all(ch in ("r", "R", "s", "o", "O") for ch in state):
        return "all_red"
    return "other"


class SumoEnvironment:
    """Wraps a SUMO simulation instance and provides an RL-compatible interface."""

    def __init__(
        self,
        config_path: Optional[str] = None,
        use_gui: bool = False,
        port: int = 8813,
        seed: int = 42,
        max_steps: int = 3600,
        demand: str = "medium",
        scenario_config: Optional[ScenarioConfig] = None,
    ):
        self.config_path = config_path or self._default_config_path()
        headless_env = os.environ.get("HEADLESS", "").lower() in ("1", "true", "yes")
        no_display_linux = os.name != "nt" and not os.environ.get("DISPLAY")
        if use_gui and (headless_env or no_display_linux):
            logger.warning("Headless server environment detected; forcing SUMO headless CLI mode.")
            use_gui = False
        self.use_gui = use_gui
        self.port = port
        self.seed = seed
        self.max_steps = max_steps
        self.demand = demand
        self.scenario_manager = ScenarioManager(scenario_config)
        self._temp_route_file: Optional[str] = None

        self._sumo_process: Optional[subprocess.Popen] = None
        self._traci = None
        self._conn = None
        self._label: Optional[str] = None
        self._connected = False
        self._error_log_path: Optional[str] = None

        # Dynamically discovered network / traffic light metadata
        self.tl_id: str = TL_ID
        self.num_phases: int = NUM_PHASES
        self.green_phases: set[int] = set(GREEN_PHASES)
        self.yellow_phases: set[int] = set(YELLOW_PHASES)
        self.all_red_phases: set[int] = set(ALL_RED_PHASES)
        self.phase_states: list[str] = []
        self.phase_names: dict[int, str] = dict(PHASE_NAMES)
        self.controlled_link_count: int = 0
        self.approach_edges: dict[str, str] = dict(APPROACH_EDGES)
        self._edge_lengths_m: dict[str, float] = {}
        self._junction_center: tuple[float, float] = (500.0, 500.0)
        self._has_phase_inspection = False

        # Simulation state
        self.current_step = 0
        self.current_phase = 0
        self.phase_steps = 0
        self.green_phase_steps = 0
        self.completed_trips = 0
        self.total_waiting_time = 0.0
        self.total_teleports = 0
        self.total_collisions = 0
        self.episode_vehicles = set()
        self._depart_times: dict[str, float] = {}
        self._travel_times: list[float] = []
        self._last_action_reason: str = ""
        self._step_metrics: list[dict] = []

        logger.info(
            "SumoEnvironment created: config=%s gui=%s port=%d seed=%d max_steps=%d demand=%s",
            self.config_path, use_gui, port, seed, max_steps, demand,
        )

    # ─── Setup ───────────────────────────────────────────────────────────────

    def _default_config_path(self) -> str:
        env_path = os.environ.get("SUMO_CONFIG_PATH") or os.environ.get("SUMO_CFG_PATH")
        if env_path:
            return env_path
        root = Path(__file__).parent.parent.parent
        return str(root / "simulation" / "configuration" / "intersection.sumocfg")

    def _get_route_file(self) -> str:
        if self.scenario_manager.config.scenario_type == "peak_hour":
            if self._temp_route_file and os.path.exists(self._temp_route_file):
                return self._temp_route_file
            self._temp_route_file = generate_peak_hour_route_file(
                demand=self.demand,
                severity=self.scenario_manager.config.severity,
                seed=self.seed,
                duration_s=self.max_steps,
            )
            return self._temp_route_file
        root = Path(self.config_path).parent.parent
        demand_file = root / "routes" / f"routes_{self.demand}.rou.xml"
        if demand_file.exists():
            return str(demand_file)
        return str(root / "routes" / "routes.rou.xml")

    # ─── Lifecycle ───────────────────────────────────────────────────────────

    def reset(self) -> np.ndarray:
        """Start (or restart) SUMO via TraCI and return the initial observation."""
        self.close()
        self._start_sumo()
        self._connect_traci()
        self._inspect_network_and_tls()

        # Reset counters
        self.current_step = 0
        self.phase_steps = 0
        self.green_phase_steps = 0
        self.completed_trips = 0
        self.total_waiting_time = 0.0
        self.total_teleports = 0
        self.total_collisions = 0
        self.episode_vehicles = set()
        self._depart_times = {}
        self._travel_times = []
        self._last_action_reason = "Initial phase"
        self._step_metrics = []

        initial_phase = sorted(self.green_phases)[0] if self.green_phases else 0
        self._set_phase(initial_phase)

        # Initialize scenario manager with actual network/lane baseline
        self.scenario_manager.reset(self._conn, self.approach_edges)

        return self._get_state()

    def step(self, action: int) -> tuple[np.ndarray, float, bool, dict]:
        """Apply a validated action and advance SUMO by 1 simulation step."""
        if not self._connected or self._conn is None:
            raise RuntimeError("SUMO is not connected. Call reset() first.")

        # Apply scheduled scenario transitions before stepping
        self.scenario_manager.on_step(self._conn, float(self.current_step))

        # Apply action with strict safety & TraCI-sync guards
        self._apply_action(action)

        # Advance simulation
        self._conn.simulationStep()
        self.current_step += 1

        # Apply rain parameters to vehicles departed on this step
        if self.scenario_manager.config.scenario_type == "heavy_rain" and self.scenario_manager.incident_active:
            self.scenario_manager.on_step(self._conn, float(self.current_step))

        # Verify SUMO stayed on the commanded phase
        actual_phase = self._get_actual_phase()
        phase_synced = actual_phase is None or actual_phase == self.current_phase
        if not phase_synced:
            logger.warning(
                "Phase drift detected at step %d: expected=%d actual=%d — re-locking.",
                self.current_step, self.current_phase, actual_phase,
            )
            self._conn.trafficlight.setPhase(self.tl_id, self.current_phase)
            self._set_phase_duration(TRACI_HOLD_DURATION_S)
            actual_phase = self._get_actual_phase()
            phase_synced = actual_phase is None or actual_phase == self.current_phase

        state = self._get_state()
        metrics = self._collect_metrics(actual_phase=actual_phase, phase_synced=phase_synced)
        self._step_metrics.append(metrics)

        reward = self._calculate_reward(metrics)
        done = self.current_step >= self.max_steps

        info = {
            "step": self.current_step,
            "tl_id": self.tl_id,
            "phase": self.current_phase,
            "actual_phase": metrics["actual_phase"],
            "phase_synced": phase_synced,
            "state_string": metrics["state_string"],
            "phase_name": self.phase_names.get(self.current_phase, f"Phase {self.current_phase}"),
            "phase_duration": self.phase_steps,
            "reason": self._last_action_reason,
            "scenario": self.scenario_manager.get_status(),
            "metrics": metrics,
        }

        return state, reward, done, info

    def activate_incident(self) -> dict:
        """Manually activate the configured scenario incident during simulation."""
        if not self._connected or self._conn is None:
            raise RuntimeError("SUMO is not connected.")
        return self.scenario_manager.activate_incident(self._conn, sim_time=float(self.current_step))

    def clear_incident(self) -> dict:
        """Manually clear the active scenario incident and restore road conditions."""
        if not self._connected or self._conn is None:
            raise RuntimeError("SUMO is not connected.")
        return self.scenario_manager.clear_incident(self._conn, sim_time=float(self.current_step))

    def close(self):
        """Close TraCI connection cleanly, log any SUMO warnings, and clean up temp logs."""
        if self._connected:
            try:
                if self._conn is not None:
                    try:
                        self._conn.close()
                    except Exception:
                        pass
                elif self._traci is not None:
                    try:
                        self._traci.close()
                    except Exception:
                        pass
                logger.debug("TraCI connection closed (label=%s).", self._label)
            except Exception as e:
                logger.warning("Error closing TraCI: %s", e)
            finally:
                self._connected = False
                self._conn = None
                self._traci = None
                self._label = None

        if self._sumo_process is not None:
            try:
                self._sumo_process.terminate()
                self._sumo_process.wait(timeout=5)
            except Exception as e:
                logger.warning("Error terminating SUMO: %s", e)
            finally:
                self._sumo_process = None

        if self._error_log_path and os.path.exists(self._error_log_path):
            try:
                with open(self._error_log_path, "r", encoding="utf-8", errors="replace") as f:
                    content = f.read().strip()
                if content:
                    lines = content.splitlines()
                    logger.warning(
                        "SUMO reported %d warning/error line(s): %s",
                        len(lines),
                        " | ".join(lines[:5]),
                    )
            except Exception:
                pass
            try:
                os.remove(self._error_log_path)
            except Exception:
                pass
            self._error_log_path = None

        if self._temp_route_file and os.path.exists(self._temp_route_file):
            try:
                os.remove(self._temp_route_file)
            except Exception:
                pass
            self._temp_route_file = None

    # ─── SUMO Process Management ─────────────────────────────────────────────

    def _find_free_port(self, preferred_port: int) -> int:
        import socket
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            try:
                s.bind(("127.0.0.1", preferred_port))
                return preferred_port
            except OSError:
                s.bind(("127.0.0.1", 0))
                return s.getsockname()[1]

    def _start_sumo(self):
        from app.core.sumo_checker import get_sumo_binary

        if not os.path.exists(self.config_path):
            raise FileNotFoundError(f"SUMO config not found: {self.config_path}")

        # Ensure output directory referenced by sumocfg exists
        out_dir = Path(self.config_path).parent / "output"
        out_dir.mkdir(parents=True, exist_ok=True)

        binary = get_sumo_binary(gui=self.use_gui)

        # Write SUMO warnings/errors to a temp log instead of suppressing them
        fd, err_path = tempfile.mkstemp(prefix="smartflow_sumo_", suffix=".log")
        os.close(fd)
        self._error_log_path = err_path

        cmd = [
            binary,
            "-c", self.config_path,
            "--seed", str(self.seed),
            "--no-step-log",
            "--quit-on-end",
            "--error-log", err_path,
            "--summary-output", str(out_dir / "summary.xml"),
            "--tripinfo-output", str(out_dir / "tripinfo.xml"),
        ]

        demand_route = self._get_route_file()
        if os.path.exists(demand_route):
            cmd += ["--route-files", demand_route]

        actual_port = self._find_free_port(self.port)
        logger.info("Starting SUMO via TraCI (port %d): %s", actual_port, " ".join(cmd))

        import traci
        self._traci = traci
        self._label = f"sumo_{actual_port}_{int(time.time() * 1000)}"

        try:
            traci.start(cmd, label=self._label, port=actual_port)
            self._conn = traci.getConnection(self._label)
            self._connected = True
            logger.info("TraCI connected on port %d (label=%s).", actual_port, self._label)
        except Exception as e:
            raise RuntimeError(f"Failed to start SUMO via TraCI on port {actual_port}: {e}") from e

    def _connect_traci(self):
        if not self._connected or self._conn is None:
            raise RuntimeError("TraCI connection to SUMO is not established.")

    # ─── Network & TLS Inspection ────────────────────────────────────────────

    def _inspect_network_and_tls(self):
        """Read actual TL ID, controlled links, phase logic, and approach edges from SUMO."""
        try:
            tl_ids = list(self._conn.trafficlight.getIDList())
        except Exception as e:
            raise RuntimeError(f"Failed to query traffic light IDs from SUMO: {e}") from e

        if not tl_ids:
            raise RuntimeError("SUMO network defines no traffic lights.")

        self.tl_id = TL_ID if TL_ID in tl_ids else tl_ids[0]

        # Read junction center for normalized vehicle coordinates
        try:
            jx, jy = self._conn.junction.getPosition(self.tl_id)
            self._junction_center = (float(jx), float(jy))
        except Exception:
            self._junction_center = (500.0, 500.0)

        # Read controlled links and discover incoming edges
        try:
            controlled_links = self._conn.trafficlight.getControlledLinks(self.tl_id)
            self.controlled_link_count = len(controlled_links)
            discovered_edges = []
            for link_group in controlled_links:
                for conn in link_group:
                    if conn and conn[0]:
                        edge_id = self._conn.lane.getEdgeID(conn[0])
                        if edge_id and edge_id not in discovered_edges:
                            discovered_edges.append(edge_id)

            # Map discovered edges to canonical directions when possible
            new_map = {}
            for edge_id in discovered_edges:
                low = edge_id.lower()
                if "north" in low:
                    new_map["north"] = edge_id
                elif "south" in low:
                    new_map["south"] = edge_id
                elif "east" in low:
                    new_map["east"] = edge_id
                elif "west" in low:
                    new_map["west"] = edge_id
            if len(new_map) == 4:
                self.approach_edges = new_map
            else:
                self.approach_edges = dict(APPROACH_EDGES)
        except Exception as e:
            logger.warning("Could not inspect controlled links dynamically: %s", e)

        # Cache approach edge lengths for density calculation
        self._edge_lengths_m = {}
        for edge_id in self.approach_edges.values():
            try:
                lane_count = max(int(self._conn.edge.getLaneNumber(edge_id)), 1)
                lane_len = float(self._conn.lane.getLength(f"{edge_id}_0"))
                self._edge_lengths_m[edge_id] = lane_len * lane_count
            except Exception:
                self._edge_lengths_m[edge_id] = 489.6 * 2

        # Read actual program logic and classify phases
        try:
            logics = self._conn.trafficlight.getAllProgramLogics(self.tl_id)
            if logics:
                active_logic = logics[0]
                phases = list(active_logic.phases)
                self.num_phases = len(phases)
                self.phase_states = [p.state for p in phases]

                greens, yellows, reds = set(), set(), set()
                names = {}
                for idx, p in enumerate(phases):
                    cls = _classify_phase_state(p.state)
                    if self.controlled_link_count and len(p.state) != self.controlled_link_count:
                        raise RuntimeError(
                            f"Traffic light '{self.tl_id}' phase {idx} state length ({len(p.state)}) "
                            f"does not match controlled links ({self.controlled_link_count})."
                        )
                    if cls == "green":
                        greens.add(idx)
                        names[idx] = PHASE_NAMES.get(idx, f"Green Phase {idx}")
                    elif cls == "yellow":
                        yellows.add(idx)
                        names[idx] = PHASE_NAMES.get(idx, f"Yellow Phase {idx}")
                    elif cls == "all_red":
                        reds.add(idx)
                        names[idx] = PHASE_NAMES.get(idx, "All Red")
                    else:
                        names[idx] = PHASE_NAMES.get(idx, f"Phase {idx}")

                self.green_phases = greens or set(GREEN_PHASES)
                self.yellow_phases = yellows
                self.all_red_phases = reds
                self.phase_names = names
                self._has_phase_inspection = True

                logger.info(
                    "TLS '%s' validated: %d controlled links, %d phases (green=%s, yellow=%s, all_red=%s).",
                    self.tl_id, self.controlled_link_count, self.num_phases,
                    sorted(self.green_phases), sorted(self.yellow_phases), sorted(self.all_red_phases),
                )
        except Exception as e:
            if isinstance(e, RuntimeError):
                raise
            logger.warning("Could not inspect program logics dynamically: %s", e)

    # ─── Phase Control ───────────────────────────────────────────────────────

    def _set_phase_duration(self, duration_s: float):
        """Hold the current phase via TraCI if the connection supports setPhaseDuration."""
        fn = getattr(self._conn.trafficlight, "setPhaseDuration", None)
        if callable(fn):
            fn(self.tl_id, float(duration_s))

    def _get_actual_phase(self) -> Optional[int]:
        fn = getattr(self._conn.trafficlight, "getPhase", None)
        if callable(fn):
            try:
                return int(fn(self.tl_id))
            except Exception:
                return None
        return None

    def _get_signal_state(self) -> str:
        fn = getattr(self._conn.trafficlight, "getRedYellowGreenState", None)
        if callable(fn):
            try:
                return str(fn(self.tl_id))
            except Exception:
                return ""
        if 0 <= self.current_phase < len(self.phase_states):
            return self.phase_states[self.current_phase]
        return ""

    def _set_phase(self, phase: int):
        """Set the traffic light to a valid phase and lock its timer to TraCI control."""
        if phase < 0 or phase >= self.num_phases:
            raise ValueError(f"Invalid phase {phase} for TL '{self.tl_id}' (0..{self.num_phases - 1})")
        self._conn.trafficlight.setPhase(self.tl_id, phase)
        self._set_phase_duration(TRACI_HOLD_DURATION_S)
        self.current_phase = phase
        self.phase_steps = 0
        if phase in self.green_phases:
            self.green_phase_steps = 0

    def _apply_action(self, action: int):
        """
        Apply action (0=keep, 1=advance) with strict safety invariants:
          - Never jumps directly between conflicting green phases.
          - Yellow phases ALWAYS last exactly YELLOW_DURATION (3s).
          - All-red clearance phases ALWAYS last exactly ALL_RED_DURATION (2s).
          - Green phases ALWAYS last >= MIN_GREEN_STEPS (10s) and <= MAX_GREEN_STEPS (60s).
        """
        # Sync guard against unexpected drift
        actual_phase = self._get_actual_phase()
        if actual_phase is not None and actual_phase != self.current_phase:
            logger.warning(
                "Re-syncing TL '%s' before action: env=%d actual=%d",
                self.tl_id, self.current_phase, actual_phase,
            )
            self._conn.trafficlight.setPhase(self.tl_id, self.current_phase)
            self._set_phase_duration(TRACI_HOLD_DURATION_S)

        phase = self.current_phase
        self.phase_steps += 1

        # Yellow clearance guard
        if phase in self.yellow_phases:
            if self.phase_steps >= YELLOW_DURATION:
                self._advance_phase()
                self._last_action_reason = f"Yellow clearance complete ({YELLOW_DURATION}s)"
            else:
                self._set_phase_duration(TRACI_HOLD_DURATION_S)
                self._last_action_reason = f"Yellow clearance ({self.phase_steps}/{YELLOW_DURATION}s)"
            return

        # All-red clearance guard
        if phase in self.all_red_phases:
            if self.phase_steps >= ALL_RED_DURATION:
                self._advance_phase()
                self._last_action_reason = f"All-red clearance complete ({ALL_RED_DURATION}s)"
            else:
                self._set_phase_duration(TRACI_HOLD_DURATION_S)
                self._last_action_reason = f"All-red clearance ({self.phase_steps}/{ALL_RED_DURATION}s)"
            return

        # Green phase handling
        self.green_phase_steps += 1

        if action == 0:
            if self.green_phase_steps >= MAX_GREEN_STEPS:
                self._advance_phase()
                self._last_action_reason = f"Max-green limit reached ({MAX_GREEN_STEPS}s) — forced switch"
            else:
                self._set_phase_duration(TRACI_HOLD_DURATION_S)
                self._last_action_reason = f"Keep phase {phase} ({self.green_phase_steps}s elapsed)"
        elif action == 1:
            if self.green_phase_steps >= MIN_GREEN_STEPS:
                self._advance_phase()
                self._last_action_reason = f"Advance from phase {phase} to next safe transition"
            else:
                self._set_phase_duration(TRACI_HOLD_DURATION_S)
                self._last_action_reason = f"Min-green guard active ({self.green_phase_steps}/{MIN_GREEN_STEPS}s)"
        else:
            self._set_phase_duration(TRACI_HOLD_DURATION_S)
            self._last_action_reason = f"Invalid action {action}; keeping phase {phase}"

    def _advance_phase(self):
        next_phase = (self.current_phase + 1) % self.num_phases
        self._set_phase(next_phase)

    # ─── State Observation ───────────────────────────────────────────────────

    def _get_state(self) -> np.ndarray:
        """Collect and normalize the 17-feature traffic state vector."""
        state = []

        for direction in ("north", "south", "east", "west"):
            edge = self.approach_edges.get(direction, APPROACH_EDGES[direction])
            try:
                vehicle_ids = [
                    vid for vid in self._conn.edge.getLastStepVehicleIDs(edge)
                    if not vid.startswith("__")
                ]
                count = len(vehicle_ids)
                queue = sum(
                    1 for vid in vehicle_ids
                    if self._conn.vehicle.getSpeed(vid) < 0.1
                )
                wait = (
                    float(np.mean([self._conn.vehicle.getWaitingTime(vid) for vid in vehicle_ids]))
                    if vehicle_ids else 0.0
                )
                speed = (
                    float(np.mean([self._conn.vehicle.getSpeed(vid) for vid in vehicle_ids]))
                    if vehicle_ids else MAX_SPEED
                )

                state.extend([
                    min(count / MAX_VEHICLES_PER_LANE, 1.0),
                    min(queue / MAX_QUEUE_LENGTH, 1.0),
                    min(wait / MAX_WAIT_TIME, 1.0),
                    min(speed / MAX_SPEED, 1.0),
                ])
            except Exception:
                state.extend([0.0, 0.0, 0.0, 1.0])

        state.append(self.current_phase / max(self.num_phases - 1, 1))
        return np.array(state, dtype=np.float32)

    # ─── Metrics ─────────────────────────────────────────────────────────────

    def _collect_vehicle_positions(self) -> list[dict]:
        """Return up to MAX_REPORTED_VEHICLES vehicles near the junction center (0..100%)."""
        positions = []
        cx, cy = self._junction_center
        span = VIEWPORT_HALF_SPAN_M
        try:
            all_ids = self._conn.vehicle.getIDList()
            for vid in all_ids:
                x, y = self._conn.vehicle.getPosition(vid)
                dx = x - cx
                dy = y - cy
                if abs(dx) > span or abs(dy) > span:
                    continue
                # Map SUMO coords (x right, y up) -> screen % (x right, y down)
                left_pct = round(((dx + span) / (2 * span)) * 100.0, 2)
                top_pct = round(((span - dy) / (2 * span)) * 100.0, 2)
                speed = float(self._conn.vehicle.getSpeed(vid))
                angle = float(self._conn.vehicle.getAngle(vid))
                road_id = str(self._conn.vehicle.getRoadID(vid))
                positions.append({
                    "id": vid,
                    "x": left_pct,
                    "y": top_pct,
                    "speed": round(speed, 2),
                    "angle": round(angle, 1),
                    "road": road_id,
                    "stopped": speed < 0.1,
                })
                if len(positions) >= MAX_REPORTED_VEHICLES:
                    break
        except Exception:
            return []
        return positions

    def _collect_metrics(self, actual_phase: Optional[int] = None, phase_synced: bool = True) -> dict:
        sim_time = float(self._conn.simulation.getTime())
        signal_state = self._get_signal_state()
        metrics = {
            "step": self.current_step,
            "sim_time": sim_time,
            "tl_id": self.tl_id,
            "phase": self.current_phase,
            "actual_phase": actual_phase if actual_phase is not None else self.current_phase,
            "phase_synced": phase_synced,
            "state_string": signal_state,
            "phase_name": self.phase_names.get(self.current_phase, f"Phase {self.current_phase}"),
            "phase_duration": self.phase_steps,
            "vehicle_counts": {},
            "queue_lengths": {},
            "waiting_times": {},
        }

        total_waiting = 0.0
        total_queue = 0.0
        total_count = 0

        for direction in ("north", "south", "east", "west"):
            edge = self.approach_edges.get(direction, APPROACH_EDGES[direction])
            try:
                vehicle_ids = [
                    vid for vid in self._conn.edge.getLastStepVehicleIDs(edge)
                    if not vid.startswith("__")
                ]
                count = len(vehicle_ids)
                queue = sum(
                    1 for vid in vehicle_ids
                    if self._conn.vehicle.getSpeed(vid) < 0.1
                )
                wait = (
                    float(np.mean([self._conn.vehicle.getWaitingTime(v) for v in vehicle_ids]))
                    if vehicle_ids else 0.0
                )

                metrics["vehicle_counts"][direction] = count
                metrics["queue_lengths"][direction] = queue
                metrics["waiting_times"][direction] = round(wait, 2)

                total_count += count
                total_queue += queue
                total_waiting += wait * count
            except Exception:
                metrics["vehicle_counts"][direction] = 0
                metrics["queue_lengths"][direction] = 0.0
                metrics["waiting_times"][direction] = 0.0

        # Track real departures, arrivals, teleports, and collisions
        arrived_this_step = 0
        try:
            for vid in self._conn.simulation.getDepartedIDList():
                if not vid.startswith("__"):
                    self._depart_times[vid] = sim_time
                    self.episode_vehicles.add(vid)

            arrived_ids = [
                vid for vid in self._conn.simulation.getArrivedIDList()
                if not vid.startswith("__")
            ]
            arrived_this_step = len(arrived_ids)
            for vid in arrived_ids:
                depart_t = self._depart_times.pop(vid, None)
                if depart_t is not None and sim_time >= depart_t:
                    self._travel_times.append(sim_time - depart_t)
            self.completed_trips += arrived_this_step
        except Exception:
            try:
                arrived_this_step = int(self._conn.simulation.getArrivedNumber())
                self.completed_trips += arrived_this_step
            except Exception:
                arrived_this_step = 0

        try:
            self.total_teleports += int(self._conn.simulation.getStartingTeleportNumber())
        except Exception:
            pass

        try:
            self.total_collisions += int(self._conn.simulation.getCollidingVehiclesNumber())
        except Exception:
            pass

        try:
            active_vehicles = sum(
                1 for vid in self._conn.vehicle.getIDList() if not vid.startswith("__")
            )
        except Exception:
            active_vehicles = total_count

        total_lane_km = sum(self._edge_lengths_m.values()) / 1000.0
        traffic_density = round(total_count / total_lane_km, 2) if total_lane_km > 0 else 0.0

        avg_travel_time = (
            round(float(np.mean(self._travel_times)), 2)
            if self._travel_times else 0.0
        )
        throughput_vph = round(self.completed_trips * 3600.0 / max(self.current_step, 1), 1)

        metrics["total_vehicles"] = total_count
        metrics["active_vehicles"] = active_vehicles
        metrics["arrived_this_step"] = arrived_this_step
        metrics["avg_queue_length"] = round(total_queue / 4.0, 2)
        metrics["avg_waiting_time"] = round(
            (total_waiting / total_count) if total_count > 0 else 0.0, 2
        )
        metrics["avg_travel_time"] = avg_travel_time
        metrics["traffic_density"] = traffic_density
        metrics["available_capacity_ratio"] = self.scenario_manager.get_status()["available_capacity_ratio"]
        metrics["scenario"] = self.scenario_manager.get_status()
        metrics["teleports"] = self.total_teleports
        metrics["collisions"] = self.total_collisions
        metrics["completed_trips"] = self.completed_trips
        metrics["throughput"] = throughput_vph
        metrics["throughput_vph"] = throughput_vph
        metrics["total_waiting_time"] = round(self.total_waiting_time + total_waiting, 2)
        metrics["vehicle_positions"] = self._collect_vehicle_positions()

        self.total_waiting_time += total_waiting
        return metrics

    # ─── Reward ──────────────────────────────────────────────────────────────

    def _calculate_reward(self, metrics: dict) -> float:
        """
        Reward = -(0.5 * wait_norm + 0.3 * queue_norm) + 0.2 * arrived_this_step_norm
        Uses per-step arrivals so reward does not drift upward over elapsed time.
        """
        w_wait = 0.5
        w_queue = 0.3
        w_through = 0.2

        avg_wait_norm = min(metrics.get("avg_waiting_time", 0.0) / MAX_WAIT_TIME, 1.0)
        avg_queue_norm = min(metrics.get("avg_queue_length", 0.0) / MAX_QUEUE_LENGTH, 1.0)
        arrived_norm = min(metrics.get("arrived_this_step", 0) / 4.0, 1.0)

        return float(
            -w_wait * avg_wait_norm
            - w_queue * avg_queue_norm
            + w_through * arrived_norm
        )

    # ─── Summary Metrics ─────────────────────────────────────────────────────

    def get_episode_summary(self) -> dict:
        if not self._step_metrics:
            return {}

        all_waits = [m["avg_waiting_time"] for m in self._step_metrics]
        all_queues = [m["avg_queue_length"] for m in self._step_metrics]
        all_densities = [m.get("traffic_density", 0.0) for m in self._step_metrics]
        avg_travel_time = (
            round(float(np.mean(self._travel_times)), 2)
            if self._travel_times else 0.0
        )

        return {
            "total_steps": self.current_step,
            "sim_time": float(self._step_metrics[-1]["sim_time"]),
            "completed_trips": self.completed_trips,
            "avg_waiting_time": round(float(np.mean(all_waits)), 2),
            "avg_queue_length": round(float(np.mean(all_queues)), 2),
            "avg_travel_time": avg_travel_time,
            "traffic_density": round(float(np.mean(all_densities)), 2),
            "scenario_type": self.scenario_manager.config.scenario_type,
            "scenario_status": self.scenario_manager.get_status(),
            "teleports": self.total_teleports,
            "collisions": self.total_collisions,
            "total_waiting_time": round(self.total_waiting_time, 2),
            "throughput_vph": round(self.completed_trips * 3600.0 / max(self.current_step, 1), 1),
        }

    def get_current_metrics(self) -> dict:
        if not self._step_metrics:
            return {
                "step": 0,
                "sim_time": 0.0,
                "tl_id": self.tl_id,
                "phase": self.current_phase,
                "actual_phase": self.current_phase,
                "phase_synced": True,
                "state_string": self._get_signal_state() if self._connected else "",
                "phase_name": self.phase_names.get(self.current_phase, "Unknown"),
                "phase_duration": self.phase_steps,
                "vehicle_counts": {"north": 0, "south": 0, "east": 0, "west": 0},
                "queue_lengths": {"north": 0.0, "south": 0.0, "east": 0.0, "west": 0.0},
                "waiting_times": {"north": 0.0, "south": 0.0, "east": 0.0, "west": 0.0},
                "total_vehicles": 0,
                "active_vehicles": 0,
                "arrived_this_step": 0,
                "avg_waiting_time": 0.0,
                "avg_queue_length": 0.0,
                "avg_travel_time": 0.0,
                "traffic_density": 0.0,
                "teleports": 0,
                "collisions": 0,
                "total_waiting_time": 0.0,
                "completed_trips": 0,
                "throughput": 0.0,
                "throughput_vph": 0.0,
                "vehicle_positions": [],
            }
        return self._step_metrics[-1]
