"""
state_manager.py
================
Centralised application state for the SmartFlow AI Python service.

Manages:
  - Active simulation state (running, paused, stopped)
  - Active training state
  - Shared locks to prevent conflicting operations
  - References to the current SUMO environment and DQN agent

Design: StateManager is attached to the FastAPI app at startup (app.state.state_manager).
API route handlers access it via dependency injection.
"""

import asyncio
import logging
from dataclasses import dataclass, field
from enum import Enum
from typing import Optional

logger = logging.getLogger(__name__)


class SimulationStatus(str, Enum):
    """Possible states of the simulation."""
    IDLE = "idle"
    RUNNING = "running"
    PAUSED = "paused"
    STOPPING = "stopping"
    STOPPED = "stopped"
    COMPLETED = "completed"
    ERROR = "error"


class TrainingStatus(str, Enum):
    """Possible states of the DQN training loop."""
    IDLE = "idle"
    RUNNING = "running"
    STOPPING = "stopping"
    STOPPED = "stopped"
    COMPLETED = "completed"
    ERROR = "error"


@dataclass
class SimulationState:
    """Snapshot of current simulation metrics."""
    status: SimulationStatus = SimulationStatus.IDLE
    sim_time: float = 0.0
    episode: int = 0
    step: int = 0
    mode: str = "fixed_time"          # "fixed_time" or "dqn"
    effective_mode: str = "fixed_time"  # "fixed_time", "dqn", or "fixed_time_fallback"
    controller_mode: str = "evaluation"  # "training" or "evaluation"
    fallback_active: bool = False
    fallback_reason: Optional[str] = None
    duration: int = 3600
    demand: str = "medium"
    seed: int = 42
    speed_multiplier: float = 1.0
    error_message: Optional[str] = None

    # Live metrics
    total_vehicles: int = 0       # Active vehicles currently on incoming edges
    active_vehicles: int = 0      # Active vehicles currently in the simulation
    completed_trips: int = 0      # Total vehicles that completed their trip
    avg_waiting_time: float = 0.0
    avg_queue_length: float = 0.0
    avg_travel_time: float = 0.0
    total_waiting_time: float = 0.0
    traffic_density: float = 0.0  # Vehicles per lane-km on incoming approaches
    teleports: int = 0
    collisions: int = 0
    throughput: float = 0.0       # Vehicles per hour (projected/actual)

    # Per-approach metrics (direction → value)
    vehicle_counts: dict = field(default_factory=lambda: {
        "north": 0, "south": 0, "east": 0, "west": 0
    })
    queue_lengths: dict = field(default_factory=lambda: {
        "north": 0.0, "south": 0.0, "east": 0.0, "west": 0.0
    })
    waiting_times: dict = field(default_factory=lambda: {
        "north": 0.0, "south": 0.0, "east": 0.0, "west": 0.0
    })

    # Traffic light
    tl_id: str = "center"
    current_phase: int = 0
    actual_phase: int = 0
    phase_synced: bool = True
    signal_state: str = ""
    current_phase_name: str = "North-South Green"
    phase_duration: float = 0.0

    # Live vehicle positions near the intersection (0..100% normalized)
    vehicle_positions: list = field(default_factory=list)

    # Real-world traffic scenario state
    scenario: dict = field(default_factory=lambda: {
        "scenario_type": "normal",
        "scenario_name": "Normal Traffic",
        "severity": "medium",
        "affected_target": None,
        "affected_target_label": "None",
        "affected_edge": None,
        "incident_active": False,
        "incident_status": "inactive",
        "incident_start_s": 0,
        "incident_duration_s": 0,
        "incident_started_at": None,
        "incident_cleared_at": None,
        "partial_closure": True,
        "available_capacity_ratio": 1.0,
        "available_capacity_pct": 100.0,
        "status_message": "Normal traffic.",
        "events": [],
    })

    # Recent AI actions (list of dicts)
    recent_actions: list = field(default_factory=list)

    # Final summary snapshot when simulation stops/completes
    last_summary: Optional[dict] = None


@dataclass
class TrainingState:
    """State of the DQN training loop."""
    status: TrainingStatus = TrainingStatus.IDLE
    total_episodes: int = 0
    current_episode: int = 0
    current_reward: float = 0.0
    epsilon: float = 1.0
    avg_loss: float = 0.0
    best_reward: float = float("-inf")
    checkpoint_exists: bool = False
    checkpoint_path: Optional[str] = None
    error_message: Optional[str] = None
    episode_history: list = field(default_factory=list)  # [{episode, reward, loss, epsilon}]
    last_evaluation: Optional[dict] = None


class StateManager:
    """
    Singleton-style manager for all shared application state.
    Thread-safe via asyncio locks.
    """

    def __init__(self):
        self.simulation = SimulationState()
        self.training = TrainingState()

        # Locks prevent concurrent conflicting operations
        self._sim_lock = asyncio.Lock()
        self._train_lock = asyncio.Lock()

        # Background task references (for cancellation)
        self._sim_task: Optional[asyncio.Task] = None
        self._train_task: Optional[asyncio.Task] = None

        # Environment and agent references (set when tasks start)
        self._sumo_env = None
        self._dqn_agent = None

        logger.info("StateManager initialised.")

    async def initialise(self):
        """Async startup: scan for SUMO, load checkpoint info."""
        from app.core.sumo_checker import check_sumo_available
        from app.core.checkpoint_manager import CheckpointManager

        sumo_ok, sumo_msg = check_sumo_available()
        if sumo_ok:
            logger.info("SUMO detected: %s", sumo_msg)
        else:
            logger.warning("SUMO not available: %s", sumo_msg)

        cm = CheckpointManager()
        if cm.checkpoint_exists():
            self.training.checkpoint_exists = True
            self.training.checkpoint_path = cm.latest_path()
            logger.info("DQN checkpoint found: %s", self.training.checkpoint_path)

    async def shutdown(self):
        """Gracefully stop all background tasks."""
        if self._sim_task and not self._sim_task.done():
            logger.info("Cancelling simulation task…")
            self._sim_task.cancel()
            try:
                await self._sim_task
            except asyncio.CancelledError:
                pass

        if self._train_task and not self._train_task.done():
            logger.info("Cancelling training task…")
            self._train_task.cancel()
            try:
                await self._train_task
            except asyncio.CancelledError:
                pass

        # Close SUMO if still connected
        if self._sumo_env is not None:
            try:
                self._sumo_env.close()
            except Exception:
                pass
