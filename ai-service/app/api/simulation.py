"""
simulation.py
=============
Simulation control API endpoints for the SmartFlow AI Python service.

Endpoints:
    GET  /simulation/status     – Current simulation status and metrics
    POST /simulation/start      – Start a new simulation
    POST /simulation/pause      – Pause the running simulation
    POST /simulation/resume     – Resume a paused simulation
    POST /simulation/stop       – Stop the simulation
    POST /simulation/reset      – Reset to idle state
    GET  /simulation/metrics    – Latest traffic metrics
"""

import asyncio
import logging
from typing import Literal, Optional

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field, field_validator

from app.core.state_manager import SimulationStatus
from environment.scenario_manager import SCENARIO_METADATA, ScenarioConfig

logger = logging.getLogger(__name__)
router = APIRouter()


# ─── Request/Response Models ──────────────────────────────────────────────────

class StartSimulationRequest(BaseModel):
    """Request body for POST /simulation/start."""
    mode: Literal["fixed_time", "dqn"] = "fixed_time"
    controller_mode: Literal["training", "evaluation"] = "evaluation"
    duration: int = Field(default=3600, ge=60, le=7200, description="Duration in seconds")
    demand: Literal["low", "medium", "high"] = "medium"
    speed_multiplier: float = Field(default=1.0, ge=0.5, le=10.0)
    seed: int = Field(default=42, ge=0)
    use_gui: bool = False
    # Optional real-world traffic scenario fields (defaults preserve Normal Traffic behavior)
    scenario_type: Literal[
        "normal", "accident", "heavy_rain", "waterlogging", "peak_hour", "road_construction"
    ] = "normal"
    affected_target: Optional[str] = None
    severity: Literal["low", "medium", "high"] = "medium"
    incident_start_s: int = Field(default=10, ge=0, le=7200)
    incident_duration_s: int = Field(default=0, ge=0, le=7200)
    partial_closure: bool = True

    @field_validator("mode")
    @classmethod
    def validate_mode(cls, v):
        return v


# ─── Endpoints ────────────────────────────────────────────────────────────────

@router.get("/scenarios")
async def list_scenarios():
    """Return metadata for all supported real-world SUMO traffic scenarios."""
    return {"scenarios": SCENARIO_METADATA}

@router.get("/status")
async def get_status(request: Request):
    """Return the current simulation status and live metrics."""
    sm = request.app.state.state_manager
    sim = sm.simulation
    return {
        "status": sim.status.value,
        "mode": sim.mode,
        "effective_mode": sim.effective_mode,
        "controller_mode": sim.controller_mode,
        "fallback_active": sim.fallback_active,
        "fallback_reason": sim.fallback_reason,
        "step": sim.step,
        "sim_time": sim.sim_time,
        "duration": sim.duration,
        "demand": sim.demand,
        "seed": sim.seed,
        "error": sim.error_message,
        "metrics": {
            "total_vehicles": sim.total_vehicles,
            "active_vehicles": sim.active_vehicles,
            "completed_trips": sim.completed_trips,
            "avg_waiting_time": sim.avg_waiting_time,
            "avg_queue_length": sim.avg_queue_length,
            "avg_travel_time": sim.avg_travel_time,
            "total_waiting_time": sim.total_waiting_time,
            "traffic_density": sim.traffic_density,
            "teleports": sim.teleports,
            "collisions": sim.collisions,
            "throughput": sim.throughput,
            "throughput_vph": sim.throughput,
        },
        "per_approach": {
            "vehicle_counts": sim.vehicle_counts,
            "queue_lengths": sim.queue_lengths,
            "waiting_times": sim.waiting_times,
        },
        "traffic_light": {
            "tl_id": sim.tl_id,
            "current_phase": sim.current_phase,
            "actual_phase": sim.actual_phase,
            "phase_synced": sim.phase_synced,
            "state_string": sim.signal_state,
            "phase_name": sim.current_phase_name,
            "phase_duration": sim.phase_duration,
        },
        "vehicle_positions": sim.vehicle_positions,
        "scenario": sim.scenario,
        "recent_actions": sim.recent_actions[-10:],
        "last_summary": sim.last_summary,
    }


@router.post("/start")
async def start_simulation(body: StartSimulationRequest, request: Request):
    """Start a new simulation. Fails if one is already running or training is active."""
    sm = request.app.state.state_manager
    from app.core.state_manager import TrainingStatus, SimulationState

    async with sm._sim_lock:
        if sm.simulation.status in (
            SimulationStatus.RUNNING,
            SimulationStatus.PAUSED,
            SimulationStatus.STOPPING,
        ):
            raise HTTPException(
                status_code=409,
                detail=f"Simulation already {sm.simulation.status.value}. Stop it first.",
            )

        if sm.training.status in (TrainingStatus.RUNNING, TrainingStatus.STOPPING):
            raise HTTPException(
                status_code=409,
                detail=f"Cannot start simulation while training is {sm.training.status.value}.",
            )

        # Validate SUMO
        from app.core.sumo_checker import check_sumo_available
        sumo_ok, sumo_msg = check_sumo_available()
        if not sumo_ok:
            raise HTTPException(
                status_code=503,
                detail=f"SUMO is not available: {sumo_msg}",
            )

        # Determine effective mode (safe fixed-time fallback if no trained DQN model exists)
        effective_mode = body.mode
        fallback_active = False
        fallback_reason = None
        if body.mode == "dqn" and body.controller_mode == "evaluation":
            from app.core.checkpoint_manager import CheckpointManager
            if not CheckpointManager().checkpoint_exists():
                effective_mode = "fixed_time_fallback"
                fallback_active = True
                fallback_reason = (
                    "No trained DQN checkpoint found; using safe Fixed-Time fallback controller."
                )
                logger.warning(fallback_reason)

        # Reset live simulation state cleanly before starting new run
        scenario_cfg = ScenarioConfig(
            scenario_type=body.scenario_type,
            affected_target=body.affected_target,
            severity=body.severity,
            incident_start_s=body.incident_start_s,
            incident_duration_s=body.incident_duration_s,
            partial_closure=body.partial_closure,
        ).normalized()
        from environment.scenario_manager import ScenarioManager as _SM
        initial_scenario_status = _SM(scenario_cfg).get_status()

        sm.simulation = SimulationState(
            status=SimulationStatus.RUNNING,
            mode=body.mode,
            effective_mode=effective_mode,
            controller_mode=body.controller_mode,
            fallback_active=fallback_active,
            fallback_reason=fallback_reason,
            duration=body.duration,
            demand=body.demand,
            seed=body.seed,
            speed_multiplier=body.speed_multiplier,
            error_message=None,
            recent_actions=[],
            last_summary=None,
            scenario=initial_scenario_status,
        )

        # Launch background task
        stop_event = asyncio.Event()
        sm._sim_stop_event = stop_event

        task = asyncio.create_task(
            _run_simulation_background(sm, body, stop_event),
            name="simulation_task",
        )
        sm._sim_task = task

    logger.info(
        "Simulation started: mode=%s scenario=%s effective_mode=%s demand=%s duration=%ds seed=%d",
        body.mode, body.scenario_type, effective_mode, body.demand, body.duration, body.seed,
    )

    return {
        "status": "started",
        "mode": body.mode,
        "scenario_type": body.scenario_type,
        "scenario": initial_scenario_status,
        "effective_mode": effective_mode,
        "fallback_active": fallback_active,
        "fallback_reason": fallback_reason,
        "controller_mode": body.controller_mode,
        "demand": body.demand,
        "duration": body.duration,
        "seed": body.seed,
    }


@router.post("/scenario/activate")
async def activate_scenario_incident(request: Request):
    """Manually activate the configured incident during a running or paused simulation."""
    sm = request.app.state.state_manager
    env = sm._sumo_env
    if env is None or sm.simulation.status not in (SimulationStatus.RUNNING, SimulationStatus.PAUSED):
        raise HTTPException(
            status_code=409,
            detail="No active simulation running. Start a scenario simulation first.",
        )
    status = env.activate_incident()
    sm.simulation.scenario = status
    return {"status": "activated", "scenario": status}


@router.post("/scenario/clear")
async def clear_scenario_incident(request: Request):
    """Manually clear an active incident and restore normal SUMO lane/driving conditions."""
    sm = request.app.state.state_manager
    env = sm._sumo_env
    if env is None or sm.simulation.status not in (SimulationStatus.RUNNING, SimulationStatus.PAUSED):
        raise HTTPException(
            status_code=409,
            detail="No active simulation running. Start a scenario simulation first.",
        )
    status = env.clear_incident()
    sm.simulation.scenario = status
    return {"status": "cleared", "scenario": status}


@router.post("/pause")
async def pause_simulation(request: Request):
    """Pause the running simulation."""
    sm = request.app.state.state_manager

    if sm.simulation.status != SimulationStatus.RUNNING:
        raise HTTPException(
            status_code=409,
            detail=f"Cannot pause: simulation is {sm.simulation.status.value}.",
        )

    sm.simulation.status = SimulationStatus.PAUSED
    logger.info("Simulation paused.")
    return {"status": "paused"}


@router.post("/resume")
async def resume_simulation(request: Request):
    """Resume a paused simulation."""
    sm = request.app.state.state_manager

    if sm.simulation.status != SimulationStatus.PAUSED:
        raise HTTPException(
            status_code=409,
            detail=f"Cannot resume: simulation is {sm.simulation.status.value}.",
        )

    sm.simulation.status = SimulationStatus.RUNNING
    logger.info("Simulation resumed.")
    return {"status": "running"}


@router.post("/stop")
async def stop_simulation(request: Request):
    """Stop the running or paused simulation and wait briefly for final summary."""
    sm = request.app.state.state_manager

    if sm.simulation.status not in (
        SimulationStatus.RUNNING,
        SimulationStatus.PAUSED,
        SimulationStatus.STOPPING,
    ):
        raise HTTPException(
            status_code=409,
            detail=f"Cannot stop: simulation is {sm.simulation.status.value}.",
        )

    sm.simulation.status = SimulationStatus.STOPPING

    # Signal background task to stop
    if hasattr(sm, "_sim_stop_event"):
        sm._sim_stop_event.set()

    # Wait briefly for clean shutdown and summary capture
    if sm._sim_task and not sm._sim_task.done():
        try:
            await asyncio.wait_for(asyncio.shield(sm._sim_task), timeout=5.0)
        except (asyncio.TimeoutError, asyncio.CancelledError, Exception):
            pass

    logger.info("Simulation stopped (status=%s).", sm.simulation.status.value)
    return {
        "status": sm.simulation.status.value,
        "summary": sm.simulation.last_summary,
    }


@router.post("/reset")
async def reset_simulation(request: Request):
    """Reset simulation to idle state."""
    sm = request.app.state.state_manager

    async with sm._sim_lock:
        if hasattr(sm, "_sim_stop_event") and sm._sim_stop_event:
            sm._sim_stop_event.set()

        # Cancel running task if any
        if sm._sim_task and not sm._sim_task.done():
            sm._sim_task.cancel()
            try:
                await sm._sim_task
            except (asyncio.CancelledError, Exception):
                pass
        sm._sim_task = None

        # Reset simulation state
        from app.core.state_manager import SimulationState
        sm.simulation = SimulationState()

    logger.info("Simulation reset.")
    return {"status": "idle"}


@router.get("/metrics")
async def get_metrics(request: Request):
    """Return the latest step metrics."""
    sm = request.app.state.state_manager
    sim = sm.simulation
    return {
        "status": sim.status.value,
        "mode": sim.mode,
        "effective_mode": sim.effective_mode,
        "fallback_active": sim.fallback_active,
        "fallback_reason": sim.fallback_reason,
        "step": sim.step,
        "sim_time": sim.sim_time,
        "total_vehicles": sim.total_vehicles,
        "active_vehicles": sim.active_vehicles,
        "completed_trips": sim.completed_trips,
        "avg_waiting_time": sim.avg_waiting_time,
        "avg_queue_length": sim.avg_queue_length,
        "avg_travel_time": sim.avg_travel_time,
        "total_waiting_time": sim.total_waiting_time,
        "traffic_density": sim.traffic_density,
        "teleports": sim.teleports,
        "collisions": sim.collisions,
        "throughput": sim.throughput,
        "throughput_vph": sim.throughput,
        "vehicle_counts": sim.vehicle_counts,
        "queue_lengths": sim.queue_lengths,
        "waiting_times": sim.waiting_times,
        "tl_id": sim.tl_id,
        "current_phase": sim.current_phase,
        "actual_phase": sim.actual_phase,
        "phase_synced": sim.phase_synced,
        "state_string": sim.signal_state,
        "phase_name": sim.current_phase_name,
        "phase_duration": sim.phase_duration,
        "vehicle_positions": sim.vehicle_positions,
        "scenario": sim.scenario,
        "recent_actions": sim.recent_actions[-10:],
        "last_summary": sim.last_summary,
    }


# ─── Background Task ─────────────────────────────────────────────────────────

async def _run_simulation_background(sm, config, stop_event: asyncio.Event):
    """
    Background coroutine that drives the simulation step loop.
    Runs until duration is reached, stop is requested, or an error occurs.
    """
    from environment.sumo_env import SumoEnvironment
    from environment.fixed_time import FixedTimeController
    from app.core.state_manager import SimulationStatus

    env = None
    completed_naturally = False
    step = 0
    total_reward = 0.0
    try:
        env = SumoEnvironment(
            use_gui=config.use_gui,
            seed=config.seed,
            max_steps=config.duration,
            demand=config.demand,
            scenario_config=ScenarioConfig(
                scenario_type=config.scenario_type,
                affected_target=config.affected_target,
                severity=config.severity,
                incident_start_s=config.incident_start_s,
                incident_duration_s=config.incident_duration_s,
                partial_closure=config.partial_closure,
            ),
        )
        sm._sumo_env = env

        state = env.reset()

        # Set up controller (with safe fixed-time fallback if DQN model unavailable)
        effective_mode = config.mode
        fallback_active = False
        fallback_reason = None
        if config.mode == "fixed_time":
            controller = FixedTimeController()
            agent = None
        else:
            from agent.dqn_agent import DQNAgent
            from app.core.checkpoint_manager import CheckpointManager
            agent = DQNAgent()
            cm = CheckpointManager()
            controller = None
            if cm.checkpoint_exists():
                try:
                    cm.load(agent)
                    sm.training.checkpoint_exists = True
                    sm.training.checkpoint_path = cm.latest_path()
                    logger.info("DQN checkpoint loaded for simulation.")
                except Exception as e:
                    if config.controller_mode == "evaluation":
                        effective_mode = "fixed_time_fallback"
                        fallback_active = True
                        fallback_reason = f"Failed to load DQN checkpoint ({e}); using safe Fixed-Time fallback."
                        logger.warning(fallback_reason)
                        agent = None
                        controller = FixedTimeController()
                    else:
                        logger.warning("Could not load checkpoint: %s. Using fresh agent.", e)
            elif config.controller_mode == "evaluation":
                effective_mode = "fixed_time_fallback"
                fallback_active = True
                fallback_reason = "No trained DQN checkpoint found; using safe Fixed-Time fallback."
                logger.warning(fallback_reason)
                agent = None
                controller = FixedTimeController()
            sm._dqn_agent = agent

        sm.simulation.effective_mode = effective_mode
        sm.simulation.fallback_active = fallback_active
        sm.simulation.fallback_reason = fallback_reason
        sm.simulation.tl_id = env.tl_id

        is_training_mode = config.mode == "dqn" and config.controller_mode == "training" and agent is not None

        while not stop_event.is_set() and sm.simulation.status in (
            SimulationStatus.RUNNING, SimulationStatus.PAUSED
        ):
            # Pause handling
            if sm.simulation.status == SimulationStatus.PAUSED:
                await asyncio.sleep(0.1)
                continue

            # Select action
            if controller is not None:
                action = controller.select_action(step, env.current_phase)
            else:
                action = agent.select_action(state, training=is_training_mode)

            # Step simulation
            next_state, reward, done, info = env.step(action)
            step += 1
            total_reward += reward

            if is_training_mode and agent is not None:
                agent.store_transition(state, action, reward, next_state, done)
                agent.train_step()

            # Update shared metrics
            metrics = env.get_current_metrics()
            sm.simulation.step = step
            sm.simulation.sim_time = metrics["sim_time"]
            sm.simulation.avg_waiting_time = metrics["avg_waiting_time"]
            sm.simulation.avg_queue_length = metrics["avg_queue_length"]
            sm.simulation.avg_travel_time = metrics["avg_travel_time"]
            sm.simulation.total_waiting_time = metrics["total_waiting_time"]
            sm.simulation.traffic_density = metrics.get("traffic_density", 0.0)
            sm.simulation.teleports = metrics.get("teleports", 0)
            sm.simulation.collisions = metrics.get("collisions", 0)
            sm.simulation.vehicle_counts = metrics["vehicle_counts"]
            sm.simulation.queue_lengths = metrics["queue_lengths"]
            sm.simulation.waiting_times = metrics["waiting_times"]
            sm.simulation.tl_id = metrics.get("tl_id", env.tl_id)
            sm.simulation.current_phase = metrics["phase"]
            sm.simulation.actual_phase = metrics.get("actual_phase", metrics["phase"])
            sm.simulation.phase_synced = metrics.get("phase_synced", True)
            sm.simulation.signal_state = metrics.get("state_string", "")
            sm.simulation.current_phase_name = metrics["phase_name"]
            sm.simulation.phase_duration = metrics["phase_duration"]
            sm.simulation.total_vehicles = metrics["total_vehicles"]
            sm.simulation.active_vehicles = metrics["active_vehicles"]
            sm.simulation.completed_trips = metrics["completed_trips"]
            sm.simulation.throughput = metrics["throughput_vph"]
            sm.simulation.vehicle_positions = metrics.get("vehicle_positions", [])
            if isinstance(metrics.get("scenario"), dict):
                sm.simulation.scenario = metrics["scenario"]

            # Record recent action
            sm.simulation.recent_actions.append({
                "step": step,
                "action": action,
                "action_name": "Keep Phase" if action == 0 else "Advance Phase",
                "reason": info.get("reason", ""),
                "phase": metrics["phase"],
                "actual_phase": metrics.get("actual_phase", metrics["phase"]),
                "phase_name": metrics["phase_name"],
                "controller": effective_mode,
                "reward": round(reward, 4) if agent is not None else None,
            })
            # Keep only last 20 actions
            sm.simulation.recent_actions = sm.simulation.recent_actions[-20:]

            state = next_state

            # Yield to event loop based on speed multiplier
            sleep_time = max(0.0, 0.05 / max(config.speed_multiplier, 0.5))
            await asyncio.sleep(sleep_time if step % 2 == 0 else 0)

            if done:
                completed_naturally = True
                break

        summary = env.get_episode_summary()
        if summary:
            summary["mode"] = config.mode
            summary["effective_mode"] = effective_mode
            summary["fallback_active"] = fallback_active
            summary["controller_mode"] = config.controller_mode
            summary["demand"] = config.demand
            summary["seed"] = config.seed
            summary["scenario_type"] = env.scenario_manager.config.scenario_type
            summary["scenario_status"] = env.scenario_manager.get_status()
            summary["total_reward"] = round(total_reward, 4) if agent is not None else None
            sm.simulation.last_summary = summary
            sm.simulation.scenario = env.scenario_manager.get_status()

        if completed_naturally and not stop_event.is_set():
            sm.simulation.status = SimulationStatus.COMPLETED
            logger.info("Simulation completed naturally at step %d.", step)
        else:
            sm.simulation.status = SimulationStatus.STOPPED
            logger.info("Simulation stopped at step %d.", step)

    except asyncio.CancelledError:
        if env:
            summary = env.get_episode_summary()
            if summary:
                summary["mode"] = config.mode
                summary["total_reward"] = round(total_reward, 4) if config.mode == "dqn" else None
                sm.simulation.last_summary = summary
        sm.simulation.status = SimulationStatus.STOPPED
        logger.info("Simulation task cancelled.")
        raise
    except Exception as e:
        logger.exception("Simulation error: %s", e)
        sm.simulation.status = SimulationStatus.ERROR
        sm.simulation.error_message = str(e)
    finally:
        if env:
            try:
                env.close()
            except Exception:
                pass
        if sm._sumo_env is env:
            sm._sumo_env = None
